# Vault rewrite rules (shared)

Used by `/obsidian-ingest` (any kind of source) and by the propagation step of `/research-deep`. If you change a rule here, it applies to both - do not copy this text elsewhere. Each caller keeps its own execution style (parallel subagents or direct edits) and its own input/output: only the rules on *what* to change in the vault live here.

## Plan before touching the filesystem

Before creating or editing any file, list in your reply (not only internally) every page you intend to create or rewrite in this run, based on what you extracted from the source: entities, concepts, project pages, raw note, log and daily, ideas. A bullet list is enough:

```
Plan:
- raw/<kind>/<file>.md (new)
- wiki/people/A.md (new, if it is a person)
- wiki/entities/X.md (new, if it is a company/tool/product)
- wiki/concepts/Y.md (rewrite)
- wiki/projects/Z.md (Key Decisions or Next steps, only if the source changes them)
- Logs/, wiki/daily/
```

If the run is interrupted halfway (rate limit, timeout, crash), this plan - visible in the session history - lets a later run compare what was planned with what actually exists in the vault.

## Rewrite the vault

- **People**: for every person mentioned, search `wiki/people/`. If the note exists, REWRITE it integrating the new facts. If not, and the user actually knows them, create it (model `person`); public figures are entities.
- **Entities**: for every company, tool, product, organization or public figure mentioned, search `wiki/entities/`. If the page exists, REWRITE it integrating the new facts - do not just append at the bottom. If not, create it (model `entity`).
- **Concepts**: for every idea, framework or method, search `wiki/concepts/`. If it exists, rewrite it with the new evidence, examples and connections - when the new content goes deeper, rewrite the whole section. If not, create it (model `concept`). If a pattern emerges across several existing concepts, create a synthesis page that links them.
- **Projects**: if the source matters for an active project (`wiki/projects/`), cite it with its wikilink in the daily entry. Touch the project note only if the source really changes it: a decision in `## Key Decisions`, a concrete step in `## Next steps`. `## Last overview` tells the state of the project and is updated by work sessions, not by ingests.
- **Contradictions**: look for vault claims that conflict with the source. If you find any, update the existing page noting the conflict, adding the new evidence, and marking which claim is more recent or authoritative. If the source SUPERSEDES old information, rewrite the old page and note what changed and why (keep the old value with its date).

## Update index, log, daily note

- `index.md`: entries for new pages are added by `scripts/build_index.py` at the end of the turn; you rewrite the description of pages you rewrote, so the index stays consistent with their content.
- Add a line to `Logs/YYYY-MM-DD.md`: `**HH:MM** - <operation> | <Title> (<kind>) - X created, Y rewritten, Z contradictions resolved`.
- Update `wiki/daily/YYYY-MM-DD.md` under `## Log`: what was ingested, pages rewritten (not only created - that is the important part), contradictions resolved, synthesis pages born from emerging patterns.

After every ingest the vault must be DIFFERENT, not just bigger.
