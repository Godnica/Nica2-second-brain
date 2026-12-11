---
name: obsidian-review
description: Generate a structured weekly or monthly review note from vault history. Use when the user asks for a weekly or monthly review or a recap of a period ("how did the week go?", "monthly review"); can also run weekly on a schedule.
---

Execute `/obsidian-review $ARGUMENTS`:

The optional argument is `weekly` or `monthly`. Ask if it is not clear from context.

1. `CLAUDE.md` is already in context: apply its rules ("AI-first rules for every note", "Common writing rules", "Propagation"); create new notes with `python3 scripts/new_note.py <type> "<title>"`
2. Determine the period: weekly = the ISO week before today; if that week already has a review in `wiki/reviews/`, the current week up to today. Monthly = the previous calendar month
3. Read the daily notes, devlogs and the operational log `Logs/YYYY-MM-DD.md` of the period: agent runs and days without a daily note are only in `Logs/`
4. Read the active projects and check for status changes
5. Read the tasks completed on the boards and in `wiki/tasks/`
6. Draft the review from the review model: `models/review/template.md` (sections; frontmatter `week`, `tasks-closed`, `tasks-open`, `daily-coverage`) and `models/review/schema.yaml` (allowed fields and formats). Cover:
   - what was accomplished, key decisions, people worked with, what was learned, what is still open
   - **Suggested questions for future Claude** - 4 to 5 questions this period's notes can answer that the user has not asked yet. Each cites at least one specific note (`[[wikilink]]`). Prefer questions that surface contradictions across notes, connect entities that appeared together without being linked, or name an unstated next action
7. Recurring open threads: compare what is still open with "Open at the end of the period" of the previous review. Check every item open in both on primary data, not on vault notes (the project repository, files, `Logs/`), and drop those that turn out closed. For each one still open that no board line or `wiki/tasks/` note tracks, add a numbered proposal at the end of "Open at the end of the period": thread → project board or `wiki/tasks/` → exact task text. Do not create the tasks: the user confirms them by number, then they go through `/obsidian-task`. Repeat the numbered proposals in your final reply
8. Create it with `python3 scripts/new_note.py review "YYYY-MM-DD — Weekly Review"` (or Monthly Review)
9. Link it from the last daily note of the period
