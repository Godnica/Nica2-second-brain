"""PreToolUse hook on Write/Edit/NotebookEdit: writing rules that do not depend on Claude's memory.

1. Templates/ is generated from the models (scripts/build_templates.py): no hand edits.
2. raw/ is append-only: new files can be created, existing ones are never modified.
3. A new note whose name breaks its model's format (title_pattern, create_title_pattern): denied.
   A new note with a name close to an existing one (note_lib.similar_notes): the first attempt is
   denied with the list of candidates; repeating the same write in the session lets it through
   (it really was a new note).
4. Per-file lock (15 s) against two processes writing the same file, released by post_write.py.

Reads the hook JSON from stdin; denies by printing permissionDecision "deny", otherwise stays silent.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from note_lib import ROOT, name_error, similar_notes  # noqa: E402

LOCK_DIR = Path(tempfile.gettempdir()) / "second-brain-write-locks"
LOCK_TTL = 15
WARN_DIR = Path(tempfile.gettempdir()) / "second-brain-guard"
TYPE_RE = re.compile(r"(?m)^type:\s*([a-z-]+)\s*$")


def deny(reason: str) -> None:
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": reason,
    }}, ensure_ascii=False))


def relative(file_path: str, root: Path) -> str | None:
    try:
        return Path(file_path).resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return None


def already_warned(session: str, rel: str) -> bool:
    """True if `rel` was already flagged in this session; otherwise records it."""
    WARN_DIR.mkdir(parents=True, exist_ok=True)
    path = WARN_DIR / f"{''.join(c for c in session if c.isalnum() or c in '-_') or 'nosession'}.json"
    try:
        warned = set(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        warned = set()
    if rel in warned:
        return True
    warned.add(rel)
    path.write_text(json.dumps(sorted(warned)), encoding="utf-8")
    return False


def check(event: dict, root: Path = ROOT) -> str | None:
    """Reason for denial, or None if the write can proceed."""
    tool = event.get("tool_name", "")
    inp = event.get("tool_input") or {}
    file_path = inp.get("file_path") or inp.get("notebook_path")
    if not file_path:
        return None
    rel = relative(file_path, root)
    if rel is None:
        return None
    exists = (root / rel).exists()

    if rel.startswith("Templates/"):
        return ("Templates/ is generated from the models: edit models/<type>/template.md, "
                "regeneration starts on its own.")
    if rel.startswith("raw/") and (exists or tool != "Write"):
        return "raw/ is append-only: you can create new files, not modify existing ones."
    if tool == "Write" and not exists:
        m = TYPE_RE.search(str(inp.get("content", ""))[:2000])
        err = name_error(rel, m.group(1) if m else None, root)
        if err:
            return f"{err}. Use python3 scripts/new_note.py <type> \"<title>\" or fix the name."
        hits = similar_notes(rel, root)
        if hits and not already_warned(str(event.get("session_id") or ""), rel):
            links = ", ".join(f"[[{h[:-3]}]]" for h in hits)
            return (f"Notes with a near-identical name already exist: {links}. If it is the same thing, update "
                    "that one; if it really is a new note, repeat the same Write and the second one goes through.")
    return None


def acquire_lock(event: dict) -> str | None:
    """Lock = md5 of the file_path, content = acquisition epoch."""
    if event.get("tool_name") not in ("Write", "Edit"):
        return None
    file_path = (event.get("tool_input") or {}).get("file_path")
    if not file_path:
        return None
    LOCK_DIR.mkdir(parents=True, exist_ok=True)
    lock = LOCK_DIR / f"{hashlib.md5(file_path.encode()).hexdigest()}.lock"
    now = int(time.time())
    try:
        age = now - int(lock.read_text().strip() or 0)
    except (OSError, ValueError):
        age = LOCK_TTL
    if age < LOCK_TTL:
        return f"File being written by another process (lock held for {age}s) - retry in a few seconds."
    lock.write_text(str(now))
    return None


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    try:
        reason = check(event) or acquire_lock(event)
    except Exception as e:  # a guard bug must never block work
        print(f"guard_write: internal error ({type(e).__name__}: {e})", file=sys.stderr)
        return 0
    if reason:
        deny(reason)
    return 0


if __name__ == "__main__":
    sys.exit(main())
