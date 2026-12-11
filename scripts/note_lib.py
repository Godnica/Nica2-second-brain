"""Primitives shared by hooks and scripts: models, near-duplicate names, preamble.

Used by hooks/guard_write.py, hooks/post_turn.py, new_note.py and build_index.py, so the rules
"search before creating" and "one-line description from the preamble" have a single implementation.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent

# Folders with free (undated) names: a near-identical name almost always means a duplicate.
# Folders in the same group are compared with each other (a person filed under entities/ is a duplicate).
NAME_GROUPS = (
    ("wiki/people", "wiki/entities", "wiki/concepts"),
    ("wiki/projects",),
    ("wiki/ideas",),
    ("wiki/tasks",),
    ("wiki/boards",),
)
PREAMBLE_HEADINGS = ("## For future Claude",)


def load_schemas(root: Path = ROOT) -> dict[str, dict]:
    """{name: schema} for every concrete model (abstract ones, like note, are excluded)."""
    out = {}
    for d in sorted(p for p in (root / "models").iterdir() if (p / "schema.yaml").is_file()):
        schema = yaml.safe_load((d / "schema.yaml").read_text(encoding="utf-8")) or {}
        if not schema.get("abstract"):
            out[schema.get("name", d.name)] = schema
    return out


def split_frontmatter(text: str) -> tuple[dict, str]:
    """(frontmatter, body); empty frontmatter if missing or invalid."""
    if text.startswith("---\n"):
        end = text.find("\n---", 4)
        if end != -1:
            try:
                fm = yaml.safe_load(text[4:end]) or {}
            except (yaml.YAMLError, ValueError):
                fm = {}
            return (fm if isinstance(fm, dict) else {}), text[end + 4:].lstrip("\n")
    return {}, text


def name_error(rel: str, model: str | None = None, root: Path = ROOT) -> str | None:
    """Why the name of a NEW note is wrong for its model (title_pattern, create_title_pattern).

    `model` is only needed where a folder hosts several models (wiki/ideas, wiki/logs); otherwise the only one is used.
    """
    path = Path(rel)
    folder = path.parent.as_posix()
    candidates = {n: s for n, s in load_schemas(root).items() if s.get("folder") == folder}
    schema = candidates.get(model) if model else (next(iter(candidates.values())) if len(candidates) == 1 else None)
    if not schema or path.suffix != ".md":
        return None
    for key in ("title_pattern", "create_title_pattern"):
        pattern = schema.get(key)
        if pattern and not re.fullmatch(pattern, path.stem):
            return f"the name '{path.stem}' does not match the format {pattern} of model {schema.get('name')}"
    return None


# --- Near-duplicate names ---------------------------------------------------

def name_tokens(stem: str) -> tuple[str, ...]:
    """Meaningful words of a file name: no accents, no parentheses, no subtitle after ' — '."""
    s = stem.split(" — ")[0]
    s = re.sub(r"\([^)]*\)", " ", s)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return tuple(re.findall(r"[a-z0-9]+", s))


def _close(a: tuple[str, ...], b: tuple[str, ...]) -> bool:
    if not a or not b:
        return False
    if a == b:
        return True
    short, long_ = (a, b) if len(a) < len(b) else (b, a)
    # "Anna" vs "Anna Smith", "Prompt Caching" vs "Prompt Caching Advanced"
    return long_[:len(short)] == short and len("".join(short)) >= 3


def group_of(folder: str) -> tuple[str, ...]:
    return next((g for g in NAME_GROUPS if folder in g), ())


def similar_notes(rel: str, root: Path = ROOT, limit: int = 5) -> list[str]:
    """Existing notes whose name is close to `rel` (relative path of a new note), within its group.

    Compares the file name and, for people and entities, the `aliases` in the frontmatter.
    """
    path = Path(rel)
    group = group_of(path.parent.as_posix())
    if not group or path.suffix != ".md":
        return []
    new = name_tokens(path.stem)
    hits = []
    for folder in group:
        for other in sorted((root / folder).glob("*.md")):
            other_rel = other.relative_to(root).as_posix()
            if other_rel == rel:
                continue
            names = [other.stem]
            if folder in ("wiki/people", "wiki/entities"):
                fm, _ = split_frontmatter(other.read_text(encoding="utf-8", errors="replace")[:4000])
                names += [a for a in (fm.get("aliases") or []) if isinstance(a, str)]
            if any(_close(new, name_tokens(n)) for n in names):
                hits.append(other_rel)
                if len(hits) >= limit:
                    return hits
    return hits


# --- Preamble ---------------------------------------------------------------

def preamble_sentence(text: str, max_len: int = 220) -> str:
    """First sentence of the `## For future Claude` preamble (empty if missing or still the placeholder)."""
    _, body = split_frontmatter(text)
    lines = body.splitlines()
    try:
        start = next(i for i, l in enumerate(lines) if l.strip() in PREAMBLE_HEADINGS) + 1
    except StopIteration:
        return ""
    chunk = []
    for line in lines[start:]:
        if line.startswith("## ") or line.startswith("# "):
            break
        chunk.append(line)
    para = re.sub(r"<!--.*?-->", " ", " ".join(chunk), flags=re.S)
    para = re.sub(r"\s+", " ", para).strip()
    if not para:
        return ""
    sentence = re.split(r"(?<=[.!?])\s", para, maxsplit=1)[0]
    return sentence if len(sentence) <= max_len else sentence[: max_len - 1].rstrip() + "…"
