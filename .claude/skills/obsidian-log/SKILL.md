---
name: obsidian-log
description: Log this work or dev session to the vault - infers the project from context. Use at the end of a work or dev session when the user asks to log it ("log this session", "write down what we did").
---

Execute `/obsidian-log`:

1. `CLAUDE.md` is already in context: apply its rules ("AI-first rules for every note", "Common writing rules", "Propagation"); create new notes with `python3 scripts/new_note.py <type> "<title>"`
2. Infer the project from the conversation; search the vault as described in `CLAUDE.md` "Searching the vault" if needed to find the right project note
3. Read the devlog model: `models/devlog/template.md` (start from it) and `models/devlog/schema.yaml` (allowed fields)
4. Fill in: date, project (`related-projects`), what was worked on, problems met, decisions made, next steps - all inferred from the conversation
5. Create it with `python3 scripts/new_note.py devlog "YYYY-MM-DD — Description"` (lands in `wiki/logs/`)
6. Update the project note: `## Last overview` (current state, with a link to the devlog) and `## Next steps`, as in the "Propagation" table of `CLAUDE.md`
7. Add an entry with a link to the devlog in the `## Log` section of today's daily note
