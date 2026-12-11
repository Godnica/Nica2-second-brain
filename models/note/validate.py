"""Validator of the root model `note` and generic validation engine of the vault.

Every child model calls `validate(path, model_dir)` of this file with its own folder: the
engine walks up the `extends` chain, merges the schemas (parent -> child) and checks the note
against the concrete model. Conventions: no H1 (the title is the file name), `ai-first: true`,
a "For future Claude" section first.

Declarative schema features:
- `pattern`: regex a string field must fully match;
- `not_before: <field>`: a date field cannot precede another date field;
- `title_pattern` (model level): regex for the file name.

Fully deterministic: standard library + PyYAML, no network, no LLM.

Usage: python3 models/note/validate.py <file.md>   (exit 0 = valid, 1 = invalid)
"""
from __future__ import annotations

import datetime
import re
import sys
from pathlib import Path

import yaml

MODEL_DIR = Path(__file__).resolve().parent

TYPES = {"string", "int", "bool", "date", "list"}
ITEM_TYPES = {"string", "wikilink"}
WIKILINK_RE = re.compile(r"^\[\[[^\[\]]+\]\]$")
FENCE_RE = re.compile(r"^(```|~~~)")
INLINE_CONFIDENCE_RE = re.compile(r"`confidence: ([a-z-]+)`")


# --- Schema -----------------------------------------------------------------

def load_chain(model_dir: Path) -> list[dict]:
    """Schemas from the root to the concrete model, following `extends`."""
    chain, seen, d = [], set(), Path(model_dir)
    while True:
        schema = yaml.safe_load((d / "schema.yaml").read_text(encoding="utf-8")) or {}
        if schema.get("name") in seen:
            raise ValueError(f"cycle in extends: {schema.get('name')}")
        seen.add(schema.get("name"))
        chain.append(schema)
        parent = schema.get("extends")
        if not parent:
            return list(reversed(chain))
        d = Path(model_dir).parent / parent


def merge(chain: list[dict]) -> tuple[dict, list[str], list[str]]:
    """Merge the chain. Returns (fields, sections, schema errors)."""
    fields: dict[str, dict] = {}
    sections: list[str] = []
    errors: list[str] = []
    for schema in chain:
        name = schema.get("name")
        for fname, spec in (schema.get("fields") or {}).items():
            old = fields.get(fname, {})
            spec = {**old, **(spec or {})}
            if old:  # redefinition: may only narrow
                if spec.get("type") != old.get("type") or spec.get("items") != old.get("items"):
                    errors.append(f"schema {name}: field '{fname}' changes type from its parent")
                if old.get("required") and not spec.get("required"):
                    errors.append(f"schema {name}: field '{fname}' cannot become optional again")
                if old.get("enum") and not set(spec["enum"]) <= set(old["enum"]):
                    errors.append(f"schema {name}: enum of '{fname}' is not a subset of the parent's")
            if spec.get("type") not in TYPES:
                errors.append(f"schema {name}: field '{fname}' has invalid type '{spec.get('type')}'")
            if "items" in spec and spec["items"] not in ITEM_TYPES:
                errors.append(f"schema {name}: field '{fname}' has invalid items '{spec['items']}'")
            if "pattern" in spec:
                try:
                    re.compile(spec["pattern"])
                except re.error as e:
                    errors.append(f"schema {name}: invalid pattern for '{fname}' ({e})")
            fields[fname] = spec
        sections += schema.get("sections") or []
    for fname, spec in fields.items():
        ref = spec.get("not_before")
        if ref and (fields.get(ref, {}).get("type") != "date" or spec.get("type") != "date"):
            errors.append(f"schema: not_before of '{fname}' must link two date fields")
    return fields, sections, errors


# --- Note --------------------------------------------------------------------

def split_frontmatter(text: str) -> tuple[str | None, list[str]]:
    lines = text.splitlines()
    if not lines or lines[0] != "---":
        return None, lines
    for i in range(1, len(lines)):
        if lines[i] == "---":
            return "\n".join(lines[1:i]), lines[i + 1:]
    return None, lines


def load_frontmatter(path: str) -> dict | None:
    """Frontmatter as a dict, None if missing or invalid (validate reports the error)."""
    try:
        raw, _ = split_frontmatter(Path(path).read_text(encoding="utf-8"))
        fm = yaml.safe_load(raw) if raw else None
    except (OSError, ValueError, yaml.YAMLError):
        return None
    return fm if isinstance(fm, dict) else None


def is_date(value) -> bool:
    if isinstance(value, datetime.datetime):
        return False
    if isinstance(value, datetime.date):
        return True
    if isinstance(value, str):
        try:
            datetime.date.fromisoformat(value)
            return len(value) == 10
        except ValueError:
            return False
    return False


def as_date(value) -> datetime.date:
    return value if isinstance(value, datetime.date) else datetime.date.fromisoformat(value)


def check_type(value, spec: dict) -> str | None:
    t = spec["type"]
    if t == "string" and not isinstance(value, str):
        return "must be a string (quote it if it contains [[...]])"
    if t == "int" and (not isinstance(value, int) or isinstance(value, bool)):
        return "must be an integer"
    if t == "bool" and not isinstance(value, bool):
        return "must be true/false"
    if t == "date" and not is_date(value):
        return "must be a YYYY-MM-DD date"
    if t == "list":
        if not isinstance(value, list):
            return "must be a list"
        items = spec.get("items")
        for v in value:
            if items in ("string", "wikilink") and not isinstance(v, str):
                return f"item {v!r} must be a string (quote wikilinks: \"[[...]]\")"
            if items == "wikilink" and not WIKILINK_RE.match(v):
                return f"item {v!r} must be a wikilink \"[[...]]\""
    if "pattern" in spec and isinstance(value, str) and not re.fullmatch(spec["pattern"], value):
        return f"value {value!r} does not match the format {spec['pattern']}"
    return None


def headings(body: list[str]) -> list[str]:
    """## headings in order, ignoring code blocks."""
    h2, in_fence = [], False
    for line in body:
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if not in_fence and line.startswith("## "):
            h2.append(line[3:].strip())
    return h2


# --- Validation ------------------------------------------------------------

def validate(path: str, model_dir: Path = MODEL_DIR) -> list[str]:
    """Return the list of errors; empty list = the note is valid for the model in `model_dir`."""
    model_dir = Path(model_dir)
    try:
        chain = load_chain(model_dir)
    except (OSError, ValueError, yaml.YAMLError) as e:
        return [f"schema: {e}"]
    model = chain[-1]
    name = model.get("name")
    if model.get("abstract"):
        return [f"model '{name}' is abstract: it cannot be instantiated"]
    fields, sections, errors = merge(chain)
    if errors:
        return errors

    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8")
    except OSError as e:
        return [f"file not readable: {e}"]
    raw, body = split_frontmatter(text)
    if raw is None:
        return ["missing YAML frontmatter delimited by '---'"]
    try:
        fm = yaml.safe_load(raw) or {}
    except yaml.YAMLError as e:
        return [f"invalid YAML frontmatter (wikilinks in lists must be quoted): {e}"]
    except ValueError as e:  # PyYAML: non-existent date, e.g. 2026-02-30
        return [f"invalid frontmatter: non-existent date ({e})"]
    if not isinstance(fm, dict):
        return ["the frontmatter must be a key: value mapping"]

    # Declared fields
    for fname, spec in fields.items():
        value = fm.get(fname)
        if value is None or value == "":
            if spec.get("required"):
                errors.append(f"missing required field: {fname}")
            elif fname in fm:
                errors.append(f"field {fname}: empty, omit the field when the value is unknown")
            continue
        err = check_type(value, spec)
        if err:
            errors.append(f"field {fname}: {err}")
        elif "enum" in spec and value not in spec["enum"]:
            errors.append(f"field {fname}: value {value!r} not allowed (allowed: {', '.join(map(str, spec['enum']))})")
        ref = spec.get("not_before")
        if ref and is_date(value) and is_date(fm.get(ref)) and as_date(value) < as_date(fm[ref]):
            errors.append(f"field {fname}: cannot precede {ref}")
    if not model.get("additional_fields", False):
        for extra in sorted(set(fm) - set(fields), key=str):
            errors.append(f"undeclared field: {extra}")

    # Rules of the note model
    if fm.get("type") is not None and fm.get("type") != name:
        errors.append(f"field type: must be '{name}', found {fm.get('type')!r}")
    if isinstance(fm.get("tags"), list) and name not in fm["tags"]:
        errors.append(f"field tags: must contain '{name}'")
    if is_date(fm.get("date")) and is_date(fm.get("updated")) and as_date(fm["updated"]) < as_date(fm["date"]):
        errors.append("field updated: cannot precede date")

    # File name and body
    title_pattern = model.get("title_pattern")
    if title_pattern and not re.fullmatch(title_pattern, p.stem):
        errors.append(f"file name '{p.stem}' does not match the format {title_pattern}")
    h2 = headings(body)
    if h2[:len(sections)] != sections:
        errors.append(f"sections: expected first {sections}, found {h2[:len(sections)]}")

    # Confidence of single claims in the body: same vocabulary as the frontmatter, without `mixed`
    inline_ok = [v for v in (fields.get("confidence") or {}).get("enum", []) if v != "mixed"]
    inline = set(INLINE_CONFIDENCE_RE.findall("\n".join(body) if isinstance(body, list) else body))
    for value in sorted(inline):
        if inline_ok and value not in inline_ok:
            errors.append(f"inline confidence {value!r} not allowed (allowed: {', '.join(inline_ok)})")
    levels = sorted(inline & set(inline_ok))
    if len(levels) >= 2 and fm.get("confidence") not in (None, "mixed"):
        errors.append(f"field confidence: inline claims have different levels ({', '.join(levels)}), use `mixed`")

    return errors


def main(argv: list[str], validate_fn=validate) -> int:
    if len(argv) != 1:
        print("usage: validate.py <file.md>", file=sys.stderr)
        return 2
    errors = validate_fn(argv[0])
    for e in errors:
        print(f"{argv[0]}: {e}")
    if not errors:
        print(f"{argv[0]}: valid")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
