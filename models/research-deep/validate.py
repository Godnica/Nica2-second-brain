"""Validator of the `research-deep` model (extends `note`).

Usage: python3 models/research-deep/validate.py <file.md>   (exit 0 = valid, 1 = invalid)
"""
import importlib.util
import sys
from pathlib import Path

MODEL_DIR = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("note_validate", MODEL_DIR.parent / "note" / "validate.py")
_parent = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_parent)


def validate(path: str, model_dir: Path = MODEL_DIR) -> list[str]:
    return _parent.validate(path, model_dir)  # no rule beyond the schema


if __name__ == "__main__":
    sys.exit(_parent.main(sys.argv[1:], validate))
