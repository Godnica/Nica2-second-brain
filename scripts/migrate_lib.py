"""Primitives for migrating typed notes: line-by-line edits, pure and idempotent.

Each function takes the text of a note and returns the edited text, touching only the lines
involved (never yaml.dump: it would reformat lists, dates and quotes). If the note is already in
the wanted shape the text comes back unchanged, so applying it twice changes nothing.
If the edit is ambiguous (e.g. renaming a field onto one that already exists) it raises ValueError:
`scripts/migrate.py` rejects the migration and writes nothing.

Usage in `models/<name>/migrations/NNN-<slug>.py` (`scripts/migrate.py` puts `scripts/` on the path):

    from migrate_lib import add_field

    VALUES = {"Alpha": "high", "Beta": "low"}

    def migrate(text, title):
        return add_field(text, "effort", VALUES[title], after="priority")

Conventions:
- frontmatter: the lines between the first two `---`;
- field: the `key:` line at column 0 plus its continuation lines (indented, or `- ` items of a
  block list);
- section: a `## <title>` line of the body, outside ``` code blocks.
"""
from __future__ import annotations

import re

_KEY = re.compile(r"[A-Za-z0-9_-]+")


def _split(text: str) -> tuple[list[str], int]:
    """Lines of the text and index of the `---` line closing the frontmatter."""
    lines = text.split("\n")
    if lines[0] != "---":
        raise ValueError("the note does not start with the frontmatter (---)")
    try:
        return lines, lines.index("---", 1)
    except ValueError:
        raise ValueError("frontmatter not closed (missing the second ---)") from None


def _field(lines: list[str], end: int, key: str) -> tuple[int, int] | None:
    """(start, exclusive end) of field `key` in the frontmatter; None if missing."""
    if not _KEY.fullmatch(key):
        raise ValueError(f"invalid key: {key!r}")
    for i in range(1, end):
        if lines[i] == f"{key}:" or lines[i].startswith(f"{key}: "):
            j = i + 1
            while j < end and lines[j].startswith((" ", "\t", "- ")):
                j += 1
            return i, j
    return None


def _headings(lines: list[str], end: int) -> list[tuple[int, str]]:
    """(index, title) of the `## title` lines of the body, in order, outside code blocks."""
    found, fence = [], False
    for i in range(end + 1, len(lines)):
        if lines[i].startswith("```"):
            fence = not fence
        elif not fence and lines[i].startswith("## "):
            found.append((i, lines[i][3:].strip()))
    return found


def add_field(text: str, key: str, value: str, after: str | None = None) -> str:
    """Adds `key: value` if the field is missing. `value` is already-written YAML ("medium", "[a, b]").

    Goes right after field `after` (which must exist) or, without `after`, at the end of the frontmatter.
    """
    lines, end = _split(text)
    if _field(lines, end, key):
        return text
    if after is None:
        pos = end
    else:
        span = _field(lines, end, after)
        if span is None:
            raise ValueError(f"field '{after}' missing: cannot tell where to insert '{key}'")
        pos = span[1]
    lines.insert(pos, f"{key}: {value}".rstrip())
    return "\n".join(lines)


def remove_field(text: str, key: str) -> str:
    """Removes field `key`, continuation lines included. If missing, nothing to do."""
    lines, end = _split(text)
    span = _field(lines, end, key)
    if span is None:
        return text
    del lines[span[0]:span[1]]
    return "\n".join(lines)


def rename_field(text: str, old: str, new: str) -> str:
    """Renames key `old` to `new`, keeping the value. Error if both are present."""
    lines, end = _split(text)
    span = _field(lines, end, old)
    if span is None:
        return text
    if _field(lines, end, new):
        raise ValueError(f"fields '{old}' and '{new}' are both present")
    lines[span[0]] = new + lines[span[0]][len(old):]
    return "\n".join(lines)


def map_values(text: str, key: str, mapping: dict[str, str]) -> str:
    """Replaces the scalar value of `key` according to `mapping` (old -> new).

    Values outside `mapping` stay; quotes, if any, are kept. A chained mapping (a new value that
    is also an old one) would not be idempotent and is rejected.
    """
    chained = {v for k, v in mapping.items() if k != v} & set(mapping)
    if chained:
        raise ValueError(f"chained mapping, not idempotent: {sorted(chained)}")
    lines, end = _split(text)
    span = _field(lines, end, key)
    if span is None:
        return text
    i, j = span
    if j > i + 1:
        raise ValueError(f"'{key}' is not a scalar value")
    raw = lines[i][len(key) + 1:].strip()
    quote = raw[0] if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "'\"" else ""
    value = raw[1:-1] if quote else raw
    if value not in mapping:
        return text
    lines[i] = f"{key}: {quote}{mapping[value]}{quote}"
    return "\n".join(lines)


def add_section(text: str, heading: str, body: str = "", after: str | None = None) -> str:
    """Adds section `## heading` (with `body`, if given) if missing.

    Goes right after section `after` (which must exist), i.e. before the following section,
    or, without `after`, at the end of the note.
    """
    lines, end = _split(text)
    heads = _headings(lines, end)
    titles = [t for _, t in heads]
    if heading in titles:
        return text
    block = [f"## {heading}", ""]
    if body.strip():
        block += body.strip("\n").split("\n") + [""]
    if after is None:
        while len(lines) > end + 1 and lines[-1] == "":
            lines.pop()
        lines += [""] + block
        return "\n".join(lines)
    if after not in titles:
        raise ValueError(f"section '{after}' missing: cannot tell where to insert '{heading}'")
    k = titles.index(after) + 1
    if k == len(heads):  # after is the last section: append at the end
        return add_section(text, heading, body)
    pos = heads[k][0]
    if lines[pos - 1] != "":
        block.insert(0, "")
    lines[pos:pos] = block
    return "\n".join(lines)


def rename_section(text: str, old: str, new: str) -> str:
    """Renames `## old` to `## new`. Error if both are present."""
    lines, end = _split(text)
    heads = dict((t, i) for i, t in reversed(_headings(lines, end)))
    if old not in heads:
        return text
    if new in heads:
        raise ValueError(f"sections '{old}' and '{new}' are both present")
    lines[heads[old]] = f"## {new}"
    return "\n".join(lines)


# --- Extensions -----------------------------------------------------------

def field_value(text: str, key: str):
    """YAML value of field `key` (None if missing or unreadable)."""
    import yaml
    lines, end = _split(text)
    span = _field(lines, end, key)
    if span is None:
        return None
    try:
        data = yaml.safe_load("\n".join(lines[span[0]:span[1]]))
    except (yaml.YAMLError, ValueError):
        return None
    return data.get(key) if isinstance(data, dict) else None


def set_field(text: str, key: str, value: str) -> str:
    """Replaces the whole field `key` (block form included) with `key: value`. If missing, appends it."""
    lines, end = _split(text)
    span = _field(lines, end, key)
    if span is None:
        return add_field(text, key, value)
    lines[span[0]:span[1]] = [f"{key}: {value}".rstrip()]
    return "\n".join(lines)


def flow_list(items: list) -> str:
    """One-line YAML list; items with special characters are double-quoted."""
    import yaml
    out = []
    for v in items:
        s = str(v)
        plain = s and not any(c in s for c in ':#[]{},&*!|>\'"%@`') and s == s.strip() and not s[0] in "-?"
        plain = plain and yaml.safe_load(s) == s  # "504", "true", "2026-01-01" stay strings
        out.append(s if plain else '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"')
    return "[" + ", ".join(out) + "]"
