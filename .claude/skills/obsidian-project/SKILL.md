---
name: obsidian-project
description: Create or update a project note - adds it to its board and to the daily note. Use when the user starts a new project or gives an update on an existing one (status, goals, decisions) that belongs in its project note.
---

Execute `/obsidian-project $ARGUMENTS`:

The argument is a project name. Handle typos and partial matches.

1. `CLAUDE.md` is already in context: apply its rules ("AI-first rules for every note", "Common writing rules", "Propagation"); create new notes with `python3 scripts/new_note.py <type> "<title>"`
2. Search `wiki/projects/` for an existing project matching the name (fuzzy - handle typos)
3. If found: show it, confirm with the user, then update it with the new facts from the conversation (status changes keep their history, per "Common writing rules")
4. If not found: `python3 scripts/new_note.py project "<Project Name>"` - it creates the project note and its board in `wiki/boards/`. Set `status` (`planned`, `active`, `paused`, `done`, `reference`) and, if useful, `area`
5. Fill in everything inferable from the conversation: what it is, goals, key people, current state (`## Last overview`), next steps, decisions
6. Put the first concrete tasks on the board (see `/obsidian-task`)
7. Link it from today's daily note

If the name looks misspelled, show what you found and confirm before proceeding.
