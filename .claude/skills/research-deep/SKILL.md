---
name: research-deep
description: Vault-first deep research - reads what the vault already knows on a topic, fills the gaps from the web, writes a delta report in Research/Deep and propagates the updates to people, projects and ideas. Use when the user asks for deep or vault-aware research, or to research a topic and update the vault.
---

Execute `/research-deep $ARGUMENTS`:

1. Resolve the topic from the argument. If none, ask which topic to research in depth.

2. **Vault baseline.** Search the vault on the topic and its synonyms (`CLAUDE.md` "Searching the vault"). Read the 3-8 most relevant notes and list, for each, what it claims and the date of the claim. These paths go in `vault-baseline-notes`.

3. **Gap analysis.** From the baseline, write 3-5 targeted questions: what is missing, what is stale (old recency markers, fast-moving facts), what the notes disagree on.

4. **Gap fill.** Answer each question with `WebSearch` (queries sent in the same turn) and `WebFetch` on the primary sources. No external scripts or API keys.

5. **Delta report.** Write it with these sections: What's New Since Vault Baseline, What's Confirmed, Contradictions / Updates Needed (naming the `[[vault path]]`), Synthesis, Recommended Vault Updates, Open Questions. Every external claim has a recency marker and its URL inline; every vault reference is a `[[wikilink]]`. Never invent facts to fill a section (`CLAUDE.md` "Common writing rules").

6. Create it with `python3 scripts/new_note.py research-deep "YYYY-MM-DD - <topic>"` and fill it following `models/research-deep/template.md` and `schema.yaml` (`topic`, `vault-baseline-notes`, `sources` with every URL, the `## For future Claude` preamble).

7. **Propagation.** Apply the "Recommended Vault Updates" following [[docs/vault-rewrite-rules]], with the delta report as the source: update the baseline notes that are stale or contradicted (keep the old value with its date), update people, projects and ideas, link the new note from today's daily note, and append a line to `Logs/YYYY-MM-DD.md`.

8. Report back: the synthesis, then "Updated [[X]], created [[Y]], linked from [[daily]]". If some questions stayed unanswered, say which.
