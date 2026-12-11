---
name: obsidian-health
description: Run a vault health check - grouped by severity, detects contradictions, concept gaps, stale claims and structural issues. Use when the user asks to check the vault for problems, contradictions or stale notes ("check the vault", "health check"); can also run weekly on a schedule.
---

Execute `/obsidian-health`:

1. Run `python3 scripts/validate_vault.py --all` (notes that break their model) and `python3 scripts/vault_health.py --json` (structural audit), then parse both outputs into categories
2. Handle each category - with parallel subagents when there is real work in several of them:
   - **Model**: notes that fail their model (from `validate_vault.py`); fix them following `models/<type>/schema.yaml` without losing information
   - **Links**: verify broken links and try to resolve them (moved or renamed notes, aliases)
   - **Duplicates**: confirm duplicates are really the same thing, not just similar names
   - **Staleness**: overdue tasks and unfilled template syntax
   - **Orphans**: orphan notes and empty folders
   - **Claims**: for each `Unsourced claims` finding (external figures in `wiki/entities/`, `wiki/concepts/`, `Research/` without year and source on the same line, rule 4 of `CLAUDE.md` "AI-first rules for every note"), look for the source in the note's `sources:` or in the linked raw note and propose the fixed line; with no source, propose removing the figure or marking it `confidence: low`
   - **Contradictions**: scan `## Key Decisions` and `wiki/decisions/` for claims that conflict with each other or were superseded by newer sources
   - **Concept gaps**: terms mentioned in 3+ different notes without a page of their own - missing concepts the vault should have
   - **Stale claims**: decision records and concept pages older than 6 months on fast-moving topics (tools, APIs, pricing, team structure)
3. Merge the results by severity:
   - 🔴 Critical: notes failing their model, broken links, unfilled template syntax, contradictions between notes
   - 🟡 Warning: duplicates, stale tasks, missing frontmatter, stale claims, unsourced claims, concept gaps
   - ⚪ Info: orphan notes, empty folders
4. Safe fixes (model errors, missing frontmatter, obvious duplicates, pages for concept gaps): offer to apply them
5. Destructive fixes (archiving, merging, resolving contradictions): list them and ask for explicit confirmation first
6. In a scheduled, unattended run: report only, apply nothing
7. Append to the operational log `Logs/YYYY-MM-DD.md`: `**HH:MM** - health | X critical, Y warnings, Z info`
