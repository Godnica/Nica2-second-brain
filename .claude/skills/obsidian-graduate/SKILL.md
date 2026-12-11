---
name: obsidian-graduate
description: Promote an idea into a full project with goals, tasks, board entries and structure. Use when the user decides to turn an existing idea into a real project ("let's make this a project", "promote this idea").
---

Execute `/obsidian-graduate $ARGUMENTS`:

The optional argument is the idea title or a keyword. If not provided, list the ideas in `wiki/ideas/` and let the user pick one.

1. `CLAUDE.md` is already in context: apply its rules ("AI-first rules for every note", "Common writing rules", "Propagation"); create new notes with `python3 scripts/new_note.py <type> "<title>"`
2. Find the idea to graduate:
   - With an argument: search `wiki/ideas/` and the daily notes for a matching idea (fuzzy match)
   - Without: list recent ideas (last 14 days first) and ask the user to pick one
3. Read the full idea note and its linked notes
4. Search the vault for related content: overlapping projects, people connected to the idea, related past decisions, similar ideas explored before (to avoid reinventing)
5. Create the project with `python3 scripts/new_note.py project "<Project Name>"` (it also creates the board) and fill it:
   - `status: planned`, `related-*` links, the idea in `sources`
   - the preamble: what this project is and why it matters
   - `## Last overview`: goals (3-5 concrete outcomes) and open questions
   - `## Next steps`: phases with priorities
6. Put the first tasks on the project board (`## 📋 Backlog`, or `## 🔴 Urgent` if pressing)
7. Update the idea note: `status: promoted`, `graduated-date`, `graduated-to: "[[wiki/projects/<Project Name>]]"`
8. Link the new project from today's daily note; offer `/obsidian-adr` if the choice had real alternatives
9. Report: what was created, what was linked, what needs the user's input

The idea does not die - it evolves: the idea note stays as the origin story, the project note becomes the plan.
