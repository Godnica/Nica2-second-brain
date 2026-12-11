"""Validator of the `task` model (extends `note`).

Usage: python3 models/task/validate.py <file.md>   (exit 0 = valid, 1 = invalid)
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

    # completed is present if and only if status = done
    if fm.get("status") == "done" and fm.get("completed") is None:
        errors.append("field completed: required with status done")
    if fm.get("status") != "done" and fm.get("completed") is not None:
        errors.append("field completed: only allowed with status done")
    return errors


if __name__ == "__main__":
    sys.exit(_parent.main(sys.argv[1:], validate))
