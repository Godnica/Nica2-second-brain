"""UserPromptSubmit hook: deterministic routing of messages that need no interpretation.

One case today: the message is a bare URL -> extra context pointing to /obsidian-ingest.
Everything else is left to the matching on skill descriptions.
"""
from __future__ import annotations

import json
import re
import sys

URL_RE = re.compile(r"https?://\S+")


def hint(prompt: str) -> str | None:
    if URL_RE.fullmatch(prompt.strip()):
        return "The message is a bare URL: invoke the obsidian-ingest skill on that URL."
    return None


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    text = hint(str(event.get("prompt") or ""))
    if text:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
