"""PostToolUse hook on Write/Edit: releases the guard_write.py lock and regenerates Templates/ when needed.

Templates/ is a copy of the model templates: when a models/<type>/template.md or schema.yaml
changes, regeneration (scripts/build_templates.py) starts here, not from memory.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from guard_write import LOCK_DIR  # noqa: E402  (same folder: one lock location for both hooks)
from note_lib import ROOT  # noqa: E402

MODEL_FILE = re.compile(r"models/[^/]+/(template\.md|schema\.yaml)")


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    file_path = (event.get("tool_input") or {}).get("file_path")
    if not file_path:
        return 0
    (LOCK_DIR / f"{hashlib.md5(file_path.encode()).hexdigest()}.lock").unlink(missing_ok=True)
    try:
        rel = Path(file_path).resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return 0
    if MODEL_FILE.fullmatch(rel):
        import build_templates
        changed = build_templates.build(ROOT)
        if changed:
            print(f"[hook] Templates/ regenerated: {', '.join(changed)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
