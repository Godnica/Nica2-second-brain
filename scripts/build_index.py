"""Sync index.md with the notes on disk: the mechanical part of /obsidian-init.

- Catalogued note missing from the index (no link reaches it): appends
  `- [[path]] — <first sentence of the preamble>` at the end of its type's section.
- Index entry (`- [[...]]` at line start) pointing to a vanished note: fixes the link if the note
  was moved (same name in another catalogued folder), otherwise removes the entry.
- Existing descriptions are never touched. When something changes, `> Last updated:` reports date and counts.

Not catalogued: wiki/daily, wiki/logs (and everything outside wiki/ and Research/).
Called at the end of every turn by hooks/post_turn.py and by /obsidian-init.

Usage: build_index.py           write
       build_index.py --check   exit 1 if the index is out of sync, listing the differences
"""
from __future__ import annotations

import argparse
import datetime
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from note_lib import ROOT, preamble_sentence  # noqa: E402

# folder -> heading of the index section (created before "## Ideas" if missing)
SECTIONS = {
    "wiki/projects": "### Projects",
    "wiki/boards": "### Boards",
    "wiki/tasks": "### Tasks",
    "wiki/people": "### People",
    "wiki/entities": "### Entities",
    "wiki/concepts": "### Concepts",
    "wiki/decisions": "### Decisions",
    "wiki/reviews": "### Reviews",
    "wiki/ideas": "## Ideas",
    "Research/Web": "## Research",
    "Research/Deep": "## Research",
}
LINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]")
ENTRY_RE = re.compile(r"^- \[\[([^\]|#]+)")


def catalogued(root: Path) -> list[str]:
    out = []
    for folder in SECTIONS:
        out += sorted(p.relative_to(root).as_posix()[:-3] for p in (root / folder).glob("*.md"))
    return out


def resolve(target: str, root: Path, by_stem: dict[str, list[str]]) -> str | None:
    """Path (without .md) reached by a wikilink, or None if it leads to no file."""
    target = target.strip()
    # "[[x.md]]" may be the note "x.md.md" (title ending in .md) or the note "x"
    for t in dict.fromkeys((target, target[:-3] if target.endswith(".md") else target)):
        if (root / f"{t}.md").is_file():
            return t
        if "/" not in t and len(by_stem.get(t, [])) == 1:
            return by_stem[t][0]
    return None


def sync(root: Path = ROOT, today: datetime.date | None = None) -> tuple[str, list[str]]:
    """(new text of index.md, list of changes)."""
    path = root / "index.md"
    text = path.read_text(encoding="utf-8")
    notes = catalogued(root)
    by_stem: dict[str, list[str]] = {}
    for n in notes:
        by_stem.setdefault(n.rsplit("/", 1)[-1], []).append(n)

    lines = text.split("\n")
    changes = []

    # 1. dead entries: fix if moved, otherwise drop
    kept = []
    for line in lines:
        m = ENTRY_RE.match(line)
        if m:
            target = m.group(1).strip()
            t = target[:-3] if target.endswith(".md") else target
            folder = t.rsplit("/", 1)[0] if "/" in t else ""
            if folder in SECTIONS and resolve(target, root, by_stem) is None and not (root / target).exists():
                moved = by_stem.get(t.rsplit("/", 1)[-1], [])
                if len(moved) == 1:
                    line = line.replace(f"[[{target}", f"[[{moved[0]}", 1)
                    changes.append(f"~ {t} -> {moved[0]}")
                else:
                    changes.append(f"- {t}")
                    continue
        kept.append(line)
    lines = kept

    # 2. notes no link reaches
    linked = {r for l in lines for m in LINK_RE.finditer(l) if (r := resolve(m.group(1), root, by_stem))}
    missing = [n for n in notes if n not in linked]
    for note in missing:
        folder = note.rsplit("/", 1)[0]
        heading = SECTIONS[folder]
        desc = preamble_sentence((root / f"{note}.md").read_text(encoding="utf-8", errors="replace"))
        entry = f"- [[{note}]]" + (f" — {desc}" if desc else "")
        if heading not in lines:
            at = lines.index("## Ideas") if "## Ideas" in lines else len(lines)
            lines[at:at] = [heading, ""]
        start = lines.index(heading) + 1
        end = start
        while end < len(lines) and not lines[end].startswith(("## ", "### ")) and lines[end].strip() != "---":
            end += 1
        while end > start and not lines[end - 1].strip():
            end -= 1
        lines.insert(end, entry)
        changes.append(f"+ {note}")

    if changes:
        today = today or datetime.date.today()
        added = sum(c.startswith("+") for c in changes)
        removed = sum(c.startswith("-") for c in changes)
        moved = sum(c.startswith("~") for c in changes)
        stamp = f"> Last updated: {today.isoformat()} (build_index: +{added} / -{removed} / ~{moved} entries)"
        lines = [stamp if l.startswith("> Last updated:") else l for l in lines]
    return "\n".join(lines), changes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    text, changes = sync()
    for c in changes:
        print(c)
    if args.check:
        return 1 if changes else 0
    if changes:
        (ROOT / "index.md").write_text(text, encoding="utf-8")
    print(f"index.md: {len(changes)} changes" if changes else "index.md: in sync")
    return 0


if __name__ == "__main__":
    sys.exit(main())
