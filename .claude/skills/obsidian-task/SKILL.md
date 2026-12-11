---
name: obsidian-task
description: Add a task to the right kanban board with inferred priority and due date. Use when the user mentions something to do ("I need to...", "remind me to...", "add a task"), standalone or for a project.
---

Execute `/obsidian-task $ARGUMENTS`:

1. `CLAUDE.md` is already in context: apply its rules ("AI-first rules for every note", "Common writing rules", "Propagation"); create new notes with `python3 scripts/new_note.py <type> "<title>"`
2. Parse the task from the argument, or from recent conversation context if no argument is given
3. Infer: priority (high/medium/low), due date, linked project, linked person
4. **Project task** (tied to a project): find its board in `wiki/boards/` (same name as the project). Add a checklist line `- [ ] <task> @{YYYY-MM-DD}` (due date only if known) to `## 🔴 Urgent` if high priority or due within 3 days, otherwise `## 📋 Backlog`. Project tasks live only on the board, never as a separate note
5. **Standalone task** (no project): `python3 scripts/new_note.py task "<title>"`, then set `status`, `priority` and `due` (model `task`; omit `due` if unknown) and list the concrete steps under `## Next actions`
6. Link the task from today's daily note (and, for a standalone task tied to a person, from their note)
