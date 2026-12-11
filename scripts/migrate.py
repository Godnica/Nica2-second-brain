"""Migration runner: realigns the notes of a model after a schema change.

A migration is `models/<model>/migrations/NNN-<slug>.py`, with the contract:

    def migrate(text: str, title: str) -> str
        # pure and idempotent: no I/O, network, date or randomness.
        # text = content of the note, title = file name without .md
        # the usual edits are already in `scripts/migrate_lib.py`

This runner acts as a transaction:
1. scope: the notes of every concrete model with <model> in its `extends` chain, i.e. the files
   in the model's `folder` with that `type` (if `note` changes, every typed note);
2. applies `migrate()` in memory and checks it is deterministic and idempotent: f(f(x)) == f(x);
3. validates the migrated notes on a copy of the vault with `scripts/validate_vault.py`: the migration
   is rejected if it introduces a problem a note did not have before (it never makes things worse);
   remaining problems (to fix with other migrations or by hand) are listed;
4. shows the diff;
5. with `--apply` saves the originals in BACKUP_DIR/<timestamp>/ and writes everything or nothing.
   Rollback: `git restore` or copy from the backup.

Usage: python3 scripts/migrate.py <model> <NNN-slug> [--apply]
Exit: 0 = ok (dry-run passed or migration applied), 1 = migration rejected, nothing written.
"""
from __future__ import annotations

import argparse
import difflib
import importlib.util
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent
BACKUP_DIR = Path(tempfile.gettempdir()) / "second-brain-migrate-backup"
sys.path.insert(0, str(SCRIPTS))  # migrations may use `from migrate_lib import ...`


class Rejected(Exception):
    """The migration cannot be applied; nothing is written."""


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def affected_models(root: Path, model: str) -> list[str]:
    """Concrete models with `model` in their `extends` chain (itself included)."""
    engine = load(root / "models" / "note" / "validate.py", "note_engine")
    result = []
    for d in sorted(p for p in (root / "models").iterdir() if (p / "schema.yaml").is_file()):
        chain = engine.load_chain(d)
        if model in [s.get("name") for s in chain] and not chain[-1].get("abstract"):
            result.append(d.name)
    return result


def objects(root: Path, models: list[str]) -> list[Path]:
    """Notes of the given models: in their folder, with that type (or folder with a single model)."""
    vv = load(root / "scripts" / "validate_vault.py", "validate_vault")
    engine = load(root / "models" / "note" / "validate.py", "note_engine")
    all_models = vv.load_models(root)
    found = []
    for name in models:
        folder = all_models[name]["folder"]
        sharing = [n for n, m in all_models.items() if m["folder"] == folder]
        for p in sorted((root / folder).glob("*.md")):
            fm = engine.load_frontmatter(str(p))
            if len(sharing) == 1 or (fm or {}).get("type") == name:
                found.append(p)
    return found


def plan(root: Path, model: str, migration: str) -> dict[Path, tuple[str, str]]:
    """{note: (old, new)} for the notes that change. Raises Rejected if something is wrong."""
    mig_path = root / "models" / model / "migrations" / f"{migration}.py"
    if not mig_path.is_file():
        raise Rejected(f"migration not found: {mig_path.relative_to(root)}")
    migrate = getattr(load(mig_path, f"migration_{migration}"), "migrate", None)
    if not callable(migrate):
        raise Rejected(f"{mig_path.relative_to(root)} does not define migrate(text, title)")
    models = affected_models(root, model)
    if not models:
        raise Rejected(f"no concrete model descends from '{model}'")

    changes: dict[Path, tuple[str, str]] = {}
    for path in objects(root, models):
        rel = path.relative_to(root)
        old = path.read_text(encoding="utf-8")
        try:
            new = migrate(old, path.stem)
            again = migrate(old, path.stem)
            twice = migrate(new, path.stem)
        except Exception as e:
            raise Rejected(f"{rel}: migrate() raised {type(e).__name__}: {e}")
        if not isinstance(new, str):
            raise Rejected(f"{rel}: migrate() must return a string")
        if again != new:
            raise Rejected(f"{rel}: migrate() is not deterministic")
        if twice != new:
            raise Rejected(f"{rel}: migrate() is not idempotent (applied twice it still changes)")
        if new != old:
            changes[path] = (old, new)
    return changes


def check_snapshot(root: Path, changes: dict[Path, tuple[str, str]]) -> tuple[list[str], list[str]]:
    """(new problems, remaining problems) of the migrated notes, computed on a copy of the vault."""
    rels = [p.relative_to(root).as_posix() for p in changes]
    vv = load(root / "scripts" / "validate_vault.py", "validate_vault")
    before = set(vv.validate_paths(rels, root))
    with tempfile.TemporaryDirectory() as tmp:
        snap = Path(tmp)
        shutil.copytree(root / "models", snap / "models", ignore=shutil.ignore_patterns("__pycache__"))
        (snap / "scripts").mkdir()
        shutil.copy(root / "scripts" / "validate_vault.py", snap / "scripts" / "validate_vault.py")
        for path, (_, new) in changes.items():
            dest = snap / path.relative_to(root)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(new, encoding="utf-8")
        after = vv.validate_paths(rels, snap)
    # a note that could not be read at all before (broken frontmatter) only now shows its problems
    unreadable = {p.split(": ", 1)[0] for p in before if "frontmatter" in p}
    return [p for p in after if p not in before and p.split(": ", 1)[0] not in unreadable], after


def apply(root: Path, changes: dict[Path, tuple[str, str]]) -> Path:
    """Saves the originals and writes everything or nothing: if a write fails, it restores."""
    backup = BACKUP_DIR / time.strftime("%Y%m%d-%H%M%S")
    for path, (old, _) in changes.items():
        dest = backup / path.relative_to(root)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(old, encoding="utf-8")
    written: list[Path] = []
    try:
        for path, (_, new) in changes.items():
            tmp = path.with_name(f".{path.name}.migrating")
            tmp.write_text(new, encoding="utf-8")
            os.replace(tmp, path)
            written.append(path)
    except BaseException:
        for path in written:
            path.write_text(changes[path][0], encoding="utf-8")
        raise
    return backup


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("model")
    parser.add_argument("migration", help="file name in models/<model>/migrations/, without .py")
    parser.add_argument("--apply", action="store_true", help="write (default: dry-run only)")
    parser.add_argument("--quiet", action="store_true", help="no diff, summary only")
    args = parser.parse_args(argv)
    try:
        changes = plan(root, args.model, args.migration)
        new_problems, remaining = check_snapshot(root, changes)
        if new_problems:
            raise Rejected("the migration introduces problems:\n" + "\n".join(f"- {p}" for p in new_problems))
    except Rejected as e:
        print(f"Migration rejected, nothing written: {e}", file=sys.stderr)
        return 1

    if not args.quiet:
        for path, (old, new) in changes.items():
            rel = str(path.relative_to(root))
            sys.stdout.writelines(difflib.unified_diff(old.splitlines(True), new.splitlines(True), rel, rel))
    total = len(objects(root, affected_models(root, args.model)))
    print(f"\n{len(changes)} notes change, {total - len(changes)} stay unchanged.")
    if remaining:
        print(f"{len(remaining)} problems remain in the migrated notes:\n" + "\n".join(f"- {p}" for p in remaining))
    if not args.apply:
        print("Dry-run: nothing written. Run again with --apply to apply.")
        return 0
    backup = apply(root, changes)
    print(f"Migration applied. Originals in {backup}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
