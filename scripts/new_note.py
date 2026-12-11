"""Create a note from its model: right folder, file name, frontmatter and sections, without composing them by hand.

Usage: new_note.py <type> "<title>" [--force] [--dry-run]
       new_note.py --list                 available types with folder, name format and description

- the title becomes the file name and must match the model's `title_pattern` (and `create_title_pattern`)
- refuses if the file exists, or if a note with a near-identical name exists (--force to create it anyway)
- `project` also creates the board wiki/boards/<title>.md, if missing
Prints the created paths: Claude fills in preamble, fields and body. The daily note, index.md and
Logs/ are updated by the end-of-turn hook.
"""
from __future__ import annotations

import argparse
import datetime
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from note_lib import ROOT, load_schemas, name_error, similar_notes  # noqa: E402

INVALID_CHARS = re.compile(r'[/\\:*?"<>|#^\[\]]')


def render(model: str, root: Path, day: datetime.date) -> str:
    return (root / "models" / model / "template.md").read_text(encoding="utf-8").replace("{{date}}", day.isoformat())


def plan(model: str, title: str, root: Path = ROOT, force: bool = False,
         day: datetime.date | None = None) -> list[tuple[str, str]]:
    """[(relative path, content)] to create; ValueError with the reason if it cannot."""
    schemas = load_schemas(root)
    if model not in schemas:
        raise ValueError(f"unknown type '{model}' (types: {', '.join(sorted(schemas))})")
    schema = schemas[model]
    title = title.strip()
    if not title or INVALID_CHARS.search(title):
        raise ValueError(f"title not valid as a file name: {title!r}")
    day = day or datetime.date.today()
    rel = f"{schema['folder']}/{title}.md"
    err = name_error(rel, model, root)
    if err:
        raise ValueError(err)
    if (root / rel).exists():
        raise ValueError(f"{rel} already exists: update it")
    hits = similar_notes(rel, root)
    if hits and not force:
        raise ValueError("notes with a near-identical name: " + ", ".join(hits) + " (update that one, or --force)")
    out = [(rel, render(model, root, day))]
    if model == "project":
        board = f"{schemas['board']['folder']}/{title}.md"
        if not (root / board).exists():
            out.append((board, render("board", root, day)))
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("model", nargs="?")
    parser.add_argument("title", nargs="?")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    if args.list:
        for name, schema in sorted(load_schemas().items()):
            desc = " ".join(str(schema.get("description", "")).split())
            name_rule = schema.get("title_pattern") or schema.get("create_title_pattern")
            pattern = f"  name: {name_rule}" if name_rule else ""
            print(f"{name:14} {schema.get('folder')}/{pattern}\n{'':14} {desc}")
        return 0
    if not (args.model and args.title):
        parser.error("<type> and <title> are required (or --list)")
    try:
        files = plan(args.model, args.title, force=args.force)
    except ValueError as e:
        print(f"new_note: {e}", file=sys.stderr)
        return 1
    for rel, content in files:
        if not args.dry_run:
            (ROOT / rel).parent.mkdir(parents=True, exist_ok=True)
            (ROOT / rel).write_text(content, encoding="utf-8")
        print(rel)
    return 0


if __name__ == "__main__":
    sys.exit(main())
