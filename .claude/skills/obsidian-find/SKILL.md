---
name: obsidian-find
description: Smart vault search - returns results with context, not just file names. Use when the user asks what the vault knows about a topic, person or project ("what do we have on X?", "search Y", "where did I write Z?").
---

Execute `/obsidian-find $ARGUMENTS`:

The argument is the search query.

1. `CLAUDE.md` is already in context: apply its rules ("AI-first rules for every note", "Common writing rules", "Propagation"); create new notes with `python3 scripts/new_note.py <type> "<title>"`
2. Search the vault as described in `CLAUDE.md` "Searching the vault": names first (file names and `aliases`), then content
3. Try variations when results are sparse (synonyms, related terms, other languages the vault uses)
4. Return results with context: note title, folder, a relevant excerpt, and the note type
5. When results are many or ambiguous, group them by type (people, projects, tasks, ...)
6. Offer to open, update or link any of the notes found

Never return bare file names: give enough context for the user to act on the results. Never say the vault has nothing on a topic before trying the variations of step 3.
