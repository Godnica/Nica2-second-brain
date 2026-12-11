---
name: obsidian-person
description: Create or update a person note from conversation context. Use when a real person the user knows is mentioned with new facts (meeting, role, contact, relationship) or the user asks to create or update their note.
---

Execute `/obsidian-person $ARGUMENTS`:

The argument is a person's name - handle typos and partial matches.

1. `CLAUDE.md` is already in context: apply its rules ("AI-first rules for every note", "Common writing rules", "Propagation"); create new notes with `python3 scripts/new_note.py <type> "<title>"`
2. Find the existing note: search the vault as described in `CLAUDE.md` "Searching the vault", on the name and the `aliases` (handles typos and partial names)
3. One match: update it with the new facts from the conversation. Several plausible matches: ask which one
4. No match: `python3 scripts/new_note.py person "First Last"` (`First (context)` if the last name is unknown); it refuses near-duplicate names
5. Fill in everything inferable from the conversation: role, company, context, relationship, `last-interaction`; never invent an email or a birthday
6. Log the interaction in today's daily note

Public figures the user has never met are entities (`entity-type: public-figure`), not people. If the name looks misspelled, show what you found and confirm before writing: never silently create a note with a misspelled name.
