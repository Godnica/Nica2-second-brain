"""Puts scripts/ on the import path, so `graph` and the engine modules import without PYTHONPATH."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
