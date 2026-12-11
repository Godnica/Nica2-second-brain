---
name: obsidian-adr
description: Record an important decision as a decision record (ADR) with context, alternatives and consequences. Use when a decision with real alternatives is taken that will constrain the following weeks - about the vault itself (new folder, new model, a workflow added or removed), a project's architecture, or a life or career choice.
---

Execute `/obsidian-adr $ARGUMENTS`:

The optional argument is the decision topic. If not provided, infer it from recent conversation.

1. `CLAUDE.md` is already in context: apply its rules ("AI-first rules for every note", "Common writing rules", "Propagation"); create new notes with `python3 scripts/new_note.py <type> "<title>"`
2. Identify the decision: from the argument or the conversation (a project was graduated, a folder reorganized, a convention adopted, a technology chosen)
3. Create it with `python3 scripts/new_note.py decision "YYYY-MM-DD — Title"` (model `decision`, `status: decided` unless it is still `proposed`) and fill it:
   - `## For future Claude`: 2-3 sentences on what was decided and why it matters
   - `## Context`: what prompted the decision - the problem or trigger
   - `## Decision`: what was decided, and the 2-3 alternatives considered
   - `## Rationale`: why this option over the others
   - `## Consequences`: what changes as a result - notes created, moved or restructured, constraints going forward
   - `related-*` links to the affected projects, people and ideas
4. Add a line with the link to the `## Key Decisions` of the related project note
5. Append to the operational log `Logs/YYYY-MM-DD.md`: `**HH:MM** - adr | Title - decision recorded`
6. Add an entry to today's daily note (`## Log`) saying what was decided, with the link

Decision records keep the vault from becoming a black box: when someone asks "why is it like this?", the ADR has the answer. Other skills may offer an ADR (`/obsidian-graduate`, `/obsidian-health`): offer, never force.
