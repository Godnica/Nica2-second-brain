"""Vault validator: every typed note must pass the validator of its model.

The model of a note comes from folder + `type`: every concrete model in `models/<name>/` declares
its `folder` (several models may share a folder, e.g. wiki/ideas/ with idea and synthesis). Typed
areas (TYPED_ROOTS) do not accept notes in folders without a model.

Incremental: in --changed / --hook mode it only looks at files git sees as changed (modified, new,
renamed, or committed) since work started, i.e. since the marker written with --mark. The marker
records the start time and the starting HEAD.

Modes:
  validate_vault.py <file.md>...          validate the given files
  validate_vault.py --all                 the whole typed vault (+ model consistency)
  validate_vault.py --changed [--since T] files changed (git) since the marker / epoch T
  validate_vault.py --mark                SessionStart/UserPromptSubmit/SubagentStart hook:
                                          reads the hook JSON from stdin and writes the marker
  validate_vault.py --hook                Stop/SubagentStop hook: validates files changed since the
                                          marker; on errors exits 2 (Claude must fix them), at most
                                          MAX_BLOCKS times per marker, then it only warns

Exit: 0 = ok, 1 = invalid notes (CLI), 2 = block (hook).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "models"
TYPED_ROOTS = ("wiki", "Research")
MARKER_DIR = Path(tempfile.gettempdir()) / "second-brain-validate"
MAX_BLOCKS = 3
PLACEHOLDERS = {"{{date}}": "2026-01-01"}


# --- Models -----------------------------------------------------------------

def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_models(root: Path = ROOT) -> dict[str, dict]:
    """{name: {"folder", "dir"}} for every concrete model."""
    models = {}
    for d in sorted(p for p in (root / "models").iterdir() if (p / "schema.yaml").is_file()):
        schema = yaml.safe_load((d / "schema.yaml").read_text(encoding="utf-8")) or {}
        if schema.get("abstract"):
            continue
        models[schema.get("name", d.name)] = {"folder": schema.get("folder"), "dir": d}
    return models


def check_models(root: Path = ROOT) -> list[str]:
    """Model consistency: files present, schema mergeable, name = folder, template valid."""
    engine = _load_module(root / "models" / "note" / "validate.py", "note_engine")
    problems = []
    for d in sorted(p for p in (root / "models").iterdir() if p.is_dir() and p.name != "__pycache__"):
        missing = [f for f in ("schema.yaml", "template.md", "validate.py") if not (d / f).is_file()]
        if missing:
            problems.append(f"models/{d.name}: missing {', '.join(missing)}")
            continue
        try:
            chain = engine.load_chain(d)
            _, _, errs = engine.merge(chain)
        except Exception as e:
            problems.append(f"models/{d.name}: schema: {e}")
            continue
        problems += [f"models/{d.name}: {e}" for e in errs]
        schema = chain[-1]
        if schema.get("name") != d.name:
            problems.append(f"models/{d.name}: name '{schema.get('name')}' differs from the folder")
        if schema.get("abstract"):
            continue
        if not schema.get("folder"):
            problems.append(f"models/{d.name}: missing folder")
        text = (d / "template.md").read_text(encoding="utf-8")
        for k, v in PLACEHOLDERS.items():
            text = text.replace(k, v)
        stem = str(schema.get("title_example", "Template"))
        if schema.get("title_pattern") and not re.fullmatch(schema["title_pattern"], stem):
            problems.append(f"models/{d.name}: title_example '{stem}' does not match title_pattern (or is missing)")
        with tempfile.TemporaryDirectory() as tmp:
            obj = Path(tmp) / f"{stem}.md"
            obj.write_text(text, encoding="utf-8")
            try:
                errs = _load_module(d / "validate.py", f"{d.name}_validate").validate(str(obj))
            except Exception as e:
                errs = [f"validate.py cannot run: {e}"]
        problems += [f"models/{d.name}: the template fails its own validator: {e}" for e in errs]
    return problems


# --- Notes ------------------------------------------------------------------

def is_typed(rel: str) -> bool:
    return rel.endswith(".md") and any(rel.startswith(root + "/") for root in TYPED_ROOTS)


def validate_file(path: Path, models: dict, root: Path = ROOT, _cache: dict = {}) -> list[str]:
    rel = path.relative_to(root).as_posix()
    folder = path.parent.relative_to(root).as_posix()
    candidates = {n: m for n, m in models.items() if m["folder"] == folder}
    if not candidates:
        return [f"{rel}: no model for folder '{folder}' (existing models: models/)"]
    engine = _cache.setdefault(f"note:{root}", _load_module(root / "models" / "note" / "validate.py", "note_engine"))
    fm = engine.load_frontmatter(str(path))
    name = fm.get("type") if fm else None
    if name not in candidates:
        if len(candidates) == 1:
            name = next(iter(candidates))  # the model validator will report the wrong type
        else:
            return [f"{rel}: type {name!r} not allowed in {folder}/ (allowed: {', '.join(sorted(candidates))})"]
    key = f"model:{root}:{name}"
    if key not in _cache:
        _cache[key] = _load_module(candidates[name]["dir"] / "validate.py", f"{name}_validate")
    try:
        errors = _cache[key].validate(str(path))
    except Exception as e:  # the validator must never let a note through because of an internal error
        errors = [f"internal validator error ({type(e).__name__}: {e})"]
    return [f"{rel}: {e}" for e in errors]


def validate_paths(rels: list[str], root: Path = ROOT) -> list[str]:
    problems = []
    if any(r.startswith("models/") for r in rels):
        problems += check_models(root)
    if any(r.startswith(("models/", "Templates/")) for r in rels) and (root / "scripts" / "build_templates.py").is_file():
        problems += _load_module(root / "scripts" / "build_templates.py", "build_templates").drift(root)
    models = load_models(root)
    for rel in sorted(set(rels)):
        path = root / rel
        if is_typed(rel) and path.is_file():
            problems += validate_file(path, models, root)
    return problems


def all_typed(root: Path = ROOT) -> list[str]:
    out = []
    for top in TYPED_ROOTS:
        out += [p.relative_to(root).as_posix() for p in (root / top).rglob("*.md")]
    return out


# --- Git: changed files -----------------------------------------------------

def git(*args: str, root: Path = ROOT) -> str:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=False).stdout


def changed_since(since: float, head: str | None, root: Path = ROOT) -> list[str]:
    """Files touched after `since`: dirty in git with mtime >= since, plus those committed since `head`."""
    rels = set()
    out = git("status", "--porcelain=v1", "-z", "--untracked-files=all", "--", *TYPED_ROOTS, "models", "Templates", root=root)
    entries = out.split("\0")
    i = 0
    while i < len(entries):
        e = entries[i]
        i += 1
        if len(e) < 4:
            continue
        status, rel = e[:2], e[3:]
        if "R" in status or "C" in status:
            i += 1  # the original path follows as a separate entry
        if "D" in status:
            continue
        try:
            if (root / rel).stat().st_mtime >= since - 1:
                rels.add(rel)
        except OSError:
            continue
    if head:
        current = git("rev-parse", "HEAD", root=root).strip()
        if current and current != head:
            diff = git("diff", "--name-only", "--diff-filter=d", f"{head}..{current}", "--", *TYPED_ROOTS, "models", "Templates", root=root)
            rels.update(line for line in diff.splitlines() if line)
    return sorted(rels)


# --- Marker (hook) ----------------------------------------------------------

def marker_path(event: dict) -> Path:
    session = str(event.get("session_id") or "nosession")
    agent = event.get("agent_id")
    name = f"{session}-{agent}" if agent else session
    return MARKER_DIR / f"{''.join(c for c in name if c.isalnum() or c in '-_')}.json"


def write_marker(event: dict, root: Path = ROOT) -> None:
    MARKER_DIR.mkdir(parents=True, exist_ok=True)
    head = git("rev-parse", "HEAD", root=root).strip() or None
    # deletions already pending at the start of the turn: hooks/post_turn.py does not attribute them to the turn
    status = git("status", "--porcelain=v1", "-z", root=root).split("\0")
    deleted = [e[3:] for e in status if len(e) > 3 and "D" in e[:2]]
    marker_path(event).write_text(json.dumps({"since": time.time(), "head": head, "blocks": 0, "deleted": deleted}), encoding="utf-8")


def read_marker(event: dict) -> tuple[Path, dict | None]:
    path = marker_path(event)
    if not path.is_file() and event.get("agent_id"):
        path = marker_path({"session_id": event.get("session_id")})  # no SubagentStart: use the turn's marker
    try:
        return path, json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return path, None


def run_hook(event: dict, root: Path = ROOT) -> int:
    path, marker = read_marker(event)
    if marker is None:
        return 0  # no recorded start of work: nothing to compare against
    problems = validate_paths(changed_since(marker["since"], marker.get("head"), root), root)
    if not problems:
        return 0
    who = f"agent {event.get('agent_type') or ''}".strip() if event.get("agent_id") else "this turn"
    report = "\n".join(f"- {p}" for p in problems)
    if marker.get("blocks", 0) >= MAX_BLOCKS:
        print(json.dumps({"systemMessage": f"validate_vault: {len(problems)} problems still open after {MAX_BLOCKS} attempts:\n{report}"}))
        return 0
    marker["blocks"] = marker.get("blocks", 0) + 1
    path.write_text(json.dumps(marker), encoding="utf-8")
    print(
        f"validate_vault: the notes touched by {who} do not match their model ({len(problems)} problems).\n"
        f"{report}\n"
        "Fix them following models/<type>/schema.yaml and models/<type>/template.md, without losing information, "
        "then finish again. Check by hand: python3 scripts/validate_vault.py <file>",
        file=sys.stderr,
    )
    return 2


# --- CLI --------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("paths", nargs="*")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--all", action="store_true")
    mode.add_argument("--changed", action="store_true")
    mode.add_argument("--mark", action="store_true")
    mode.add_argument("--hook", action="store_true")
    parser.add_argument("--since", type=float, help="epoch for --changed (default: last 24h)")
    args = parser.parse_args(argv)

    if args.mark or args.hook:
        try:
            event = json.load(sys.stdin)
        except ValueError:
            event = {}
        if args.mark:
            write_marker(event)
            return 0
        try:
            return run_hook(event)
        except Exception as e:  # a validator bug must never block work
            print(json.dumps({"systemMessage": f"validate_vault: internal error ({type(e).__name__}: {e})"}))
            return 0

    if args.all:
        rels = all_typed() + ["models/"]
    elif args.changed:
        rels = changed_since(args.since if args.since is not None else time.time() - 86400, None)
    else:
        rels = [Path(os.path.abspath(p)).relative_to(ROOT).as_posix() for p in args.paths]
    problems = validate_paths(rels)
    for p in problems:
        print(p)
    checked = sum(1 for r in rels if is_typed(r))
    print(f"\n{checked} notes checked, {len(problems)} problems" if problems else f"{checked} notes checked: ok")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
