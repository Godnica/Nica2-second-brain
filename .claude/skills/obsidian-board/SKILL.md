---
name: obsidian-board
description: Show or update a kanban board - flags overdue items, updates from conversation. Use when the user asks to see or update a project board, what is open or overdue on a project ("how is the X board?", "move Y to done").
---

Execute `/obsidian-board $ARGUMENTS`:

The optional argument is a board name. Handle typos and partial matches.

1. `CLAUDE.md` is already in context: apply its rules ("AI-first rules for every note", "Common writing rules", "Propagation"); create new notes with `python3 scripts/new_note.py <type> "<title>"`
2. If a board name is given, search `wiki/boards/` for it (fuzzy match)
3. If no name is given, list the available boards and ask which one
4. Read and show the current state: columns (`🔴 Urgent`, `📋 Backlog`, `🔄 In progress`, `✅ Done`), item counts, overdue items (past `@{date}`)
5. Ask whether the user wants to make updates - if yes, infer the changes from conversation context
6. Move completed items to `✅ Done` as `- [x]`, add new items to the right column, set the board's `updated:` to today
7. Flag items that are overdue or have sat in the same column for more than a week
