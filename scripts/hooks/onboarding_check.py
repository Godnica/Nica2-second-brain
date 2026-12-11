"""SessionStart / UserPromptSubmit hook: until the vault has an owner, every session starts from /onboarding.

The vault is onboarded when SOUL.md exists (written by scripts/onboarding.py). Until then this hook
adds context telling Claude to run the onboarding skill first; afterwards it is silent and costs nothing.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
MESSAGE = ("This vault is not onboarded yet (SOUL.md is missing). Before anything else, greet the user and run "
           "the `onboarding` skill to learn who they are; only answer an unrelated request first if they insist.")


def context(event: dict, root: Path = ROOT) -> dict | None:
    if (root / "SOUL.md").is_file():
        return None
    name = event.get("hook_event_name") or "SessionStart"
    if name not in ("SessionStart", "UserPromptSubmit"):
        return None
    return {"hookSpecificOutput": {"hookEventName": name, "additionalContext": MESSAGE}}


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        event = {}
    out = context(event)
    if out:
        print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
