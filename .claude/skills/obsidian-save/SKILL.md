---
name: obsidian-save
description: Save everything worth keeping from this conversation to the vault. Use when the user asks to save the conversation, or at the end of a discussion with decisions, tasks, people or ideas worth keeping ("save this", "save everything").
---

Execute `/obsidian-save`:

1. `CLAUDE.md` is already in context: apply its rules ("AI-first rules for every note", "Common writing rules", "Propagation"); create new notes with `python3 scripts/new_note.py <type> "<title>"`
2. Scan the whole conversation and list every vault-worthy item: decisions, tasks, people, projects started, ideas, learnings, and findings worth a concept or entity page
3. Group the items by type: people, projects, tasks, decisions, ideas, concepts/entities
4. Handle each group - with parallel subagents when there are several groups with real work, directly otherwise:
   - **People**: search each person, create or update the note, log the interaction
   - **Projects**: search each project, create or update the note
   - **Tasks**: add them to the right board columns or `wiki/tasks/` (see `/obsidian-task`)
   - **Decisions**: append to the `## Key Decisions` of the right project; a decision record in `wiki/decisions/` when it qualifies (see "Propagation")
   - **Ideas**: search `wiki/ideas/` for related notes, create or append
   - **Knowledge**: findings, frameworks, tools → update or create pages in `wiki/concepts/` or `wiki/entities/`
5. When everything is written: add an entry to today's daily note with links to what was saved
6. Report back a clean list of what was saved and where

Search before creating anything - duplicate notes are vault rot. Never leave an orphaned note.
