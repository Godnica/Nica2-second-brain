---
name: idea-discovery
description: Surface 3-5 next-direction candidates by reading ungraduated ideas, open project questions and orphan research notes - what is worth working on next. Use when the user asks what to work on next, which idea to pick up, or for a ranking of directions ("what should I work on now?", "which ideas are worth it?").
---

Execute `/idea-discovery`:

Answers "what is worth doing next" from material already in the vault. Distinct from `/obsidian-graduate` (which promotes one chosen idea into a project): this ranks several candidate directions so the user can pick one.

1. Gather candidate signals - list and grep exhaustively, never assume something is absent without looking:
   - Ungraduated ideas in `wiki/ideas/` (status `captured` or `exploring`, or no status; not `promoted`).
   - Open questions in active project notes (open questions, unresolved decisions, stale `## Next steps`).
   - Orphan research notes in `Research/` that no project links to.
2. Rank the candidates with a simple, stated heuristic: recency (touched recently), pull (how many notes reference or depend on it), momentum (does anything already build toward it). State the heuristic in the output so the ranking can be audited.
3. For each of the top 3-5 write: the candidate, why now, the `[[source notes]]`, and the smallest next step that would move it forward.
4. Optionally suggest `/research <topic>` on a candidate to pull outside signal before committing, or `/obsidian-graduate` to promote one into a project.
5. Save the shortlist with `python3 scripts/new_note.py synthesis "YYYY-MM-DD - discovery"` (model `synthesis`, ranking under `## Ranking`, source links in `sources`). Do NOT graduate anything: this command only surfaces and ranks.
