---
name: obsidian-capture
description: Quick idea capture - zero friction, saves to wiki/ideas/ and mentions it in the daily note. Use when the user throws out an idea to keep for later, without asking for analysis ("I have an idea", "note this idea", "what if we...").
---

Execute `/obsidian-capture $ARGUMENTS`:

The optional argument is the idea text. If not provided, take the most recent idea or thought from the conversation.

1. `CLAUDE.md` is already in context: apply its rules ("AI-first rules for every note", "Common writing rules", "Propagation"); create new notes with `python3 scripts/new_note.py <type> "<title>"`
2. Take the argument as the idea, or pull it from recent conversation context
3. Search `wiki/ideas/` for a related existing note - if found, append to it
4. If new: `python3 scripts/new_note.py idea "<descriptive title>"` (model `idea`; leave `status` out while it is only captured)
5. Write the idea with any supporting context from the conversation, under `## Why` and `## What it would change`
6. Add a short mention in today's daily note under `## Log`
