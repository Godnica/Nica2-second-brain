"""Generate Templates/ (Obsidian templates for notes created by hand) from the models.

Every concrete model `models/<name>/` produces `Templates/<Name>.md`, an exact copy of its
`template.md`: the model stays the source of truth, Templates/ is never edited by hand.
Files in Templates/ that match no model are removed.

Usage: python3 scripts/build_templates.py           -> write
       python3 scripts/build_templates.py --check   -> exit 1 if Templates/ is out of sync
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def template_name(model: str) -> str:
    """`research-deep` -> `Research Deep.md`."""
    return " ".join(w.capitalize() for w in model.split("-")) + ".md"


def planned(root: Path = ROOT) -> dict[Path, str]:
    """{Templates/ file: expected content} for every concrete model."""
    out = {}
    for d in sorted(p for p in (root / "models").iterdir() if (p / "schema.yaml").is_file()):
        schema = yaml.safe_load((d / "schema.yaml").read_text(encoding="utf-8")) or {}
        if schema.get("abstract") or not (d / "template.md").is_file():
            continue
        out[root / "Templates" / template_name(d.name)] = (d / "template.md").read_text(encoding="utf-8")
    return out


def drift(root: Path = ROOT) -> list[str]:
    """Differences between Templates/ and the models; empty list = in sync."""
    want = planned(root)
    problems = []
    for path, content in want.items():
        if not path.is_file() or path.read_text(encoding="utf-8") != content:
            problems.append(f"{path.relative_to(root)}: out of sync with its model (run scripts/build_templates.py)")
    folder = root / "Templates"
    if folder.is_dir():
        for path in sorted(folder.glob("*.md")):
            if path not in want:
                problems.append(f"{path.relative_to(root)}: no matching model (run scripts/build_templates.py)")
    return problems


def build(root: Path = ROOT) -> list[str]:
    want = planned(root)
    (root / "Templates").mkdir(exist_ok=True)
    changed = []
    for path, content in want.items():
        if not path.is_file() or path.read_text(encoding="utf-8") != content:
            path.write_text(content, encoding="utf-8")
            changed.append(f"wrote {path.relative_to(root)}")
    for path in sorted((root / "Templates").glob("*.md")):
        if path not in want:
            path.unlink()
            changed.append(f"removed {path.relative_to(root)}")
    return changed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    if args.check:
        problems = drift()
        print("\n".join(problems) or "Templates/ in sync with the models")
        return 1 if problems else 0
    print("\n".join(build()) or "Templates/ already in sync")
    return 0


if __name__ == "__main__":
    sys.exit(main())
