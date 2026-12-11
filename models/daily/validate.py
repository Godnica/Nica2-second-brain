"""Validator of the `daily` model (extends `note`).

Usage: python3 models/daily/validate.py <file.md>   (exit 0 = valid, 1 = invalid)
"""
import importlib.util
import sys
from pathlib import Path

MODEL_DIR = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("note_validate", MODEL_DIR.parent / "note" / "validate.py")
_parent = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_parent)


def validate(path: str, model_dir: Path = MODEL_DIR) -> list[str]:
    errors = _parent.validate(path, model_dir)
    fm = _parent.load_frontmatter(path)
    if fm is None:
        return errors  # invalid file or frontmatter: already reported by note

    # one daily per day: date matches the file name
    title = Path(path).stem
    if _parent.is_date(title) and _parent.is_date(fm.get("date")) and _parent.as_date(fm["date"]) != _parent.as_date(title):
        errors.append(f"field date: must match the file name {title}")
    elif not _parent.is_date(title):
        errors.append(f"file name '{title}': must be an existing YYYY-MM-DD date")
    return errors


if __name__ == "__main__":
    sys.exit(_parent.main(sys.argv[1:], validate))
