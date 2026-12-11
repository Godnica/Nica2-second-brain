# Operating Manual — Second Brain

> Source of truth on how Claude works in this vault. Rules that hooks, validator and tests already enforce on their own are not repeated here: they are in [[scripts/README.md]] and [[models/README.md]].

## First run

If `SOUL.md` does not exist, the vault has no owner yet: before anything else, run the `onboarding` skill. It interviews the owner and generates `SOUL.md`, `CRITICAL_FACTS.md`, their person note and their project notes. A hook reminds you of this at the start of every session until it is done.

## AI-first rules for every note

The vault is read by future Claude, not by the owner: every note must stand on its own when a search retrieves it. This applies to skills, agents and direct writes.

1. **Self-contained:** the note explains itself without surrounding context; backlinks are not enough to give it meaning.
2. **Preamble:** the first section is exactly `## For future Claude` and holds 2-3 plain sentences: what the note is and why it matters.
3. **Structure from the model:** create a new note with `python3 scripts/new_note.py <type> "<title>"` (folder, file name and frontmatter come from the template; `--list` shows the types). Of the optional fields, set only those whose value you know.
4. **External claims** (not stated by the owner nor already in the vault: web, videos, documents): on the same line, the year-month and the source, i.e. the URL or, when the note has a single source, the one in `sources:`. Example: "Mem0 raised $24M (as of 2026-04, <url>)".
5. **Wikilinks** for every person, project, idea, decision or concept mentioned.
6. **Confidence**, one vocabulary for the frontmatter (`confidence:`) and for single claims (`` `confidence: <value>` ``); if inline claims have different levels, the frontmatter is `mixed`:
   - `stated` — stated by the owner or by the source itself, not independently verified;
   - `measured` — verified by Claude on primary data (code, git, API, files);
   - `high` — official or primary source, or several independent sources agreeing;
   - `medium` — a single reliable secondary source;
   - `low` — weak, isolated source, or contradicted by others;
   - `speculation` — inference of the second brain, no source.
7. **Language:** note bodies in the vault language stated in `CRITICAL_FACTS.md`; headings fixed by the models stay as they are; technical terms, quotes and proper names in their original language.

## Check the real state before acting

Before declaring a bug, drafting a fix or writing about how something works: read the code, the schema, the branch, the config or the live data. Speculating from stale context produces drafts that contradict reality.

## Common writing rules

1. **Search before creating:** if the note exists, update it. The write hook blocks near-identical names; duplicates in meaning (same topic, different name) you only find by searching.
2. **No false absence, no inventions:** never say "the vault has nothing on X" without actually searching. If a fact is missing, the section stays short or empty.
3. **Keep history of facts that change** (role, status, figure, decision): keep the old value with its date, "X (until 2026-09) → Y (from 2026-10)", or move it to a history section.
4. **Fast-moving facts** (counts, balances, status of something in progress): never in the present tense without a date. Either a dated snapshot, or a pointer to the source of truth with the last observed value and its date. Daily notes, logs and reviews are snapshots: they are not updated afterwards.
5. **Names:** projects, entities, concepts and ideas get a descriptive title without dates; people `First Last`, or `First (context)` when the last name is unknown.

## Searching the vault

When the owner asks what the vault knows about a topic ("what do we have on X", "where did I write Y"), use the `obsidian-find` skill. When you search on your own, to answer or before writing:

- **With the graph layer** (the `graph_search`, `graph_rag`, `graph_query`, `graph_neighbors` tools are available; installed with `scripts/graph/install.sh`): use them first. `graph_search` for a topic (by meaning, not only by word), `graph_rag` for a question that needs the surrounding notes, `graph_query` for structured lists (`{"type": "task", "done": false, "in_project": "wiki/projects/X.md"}`), `graph_neighbors` for what is linked to a note. Hits are compact: `Read` the id for the whole note. Fall back to `grep` only if the graph finds nothing relevant.
- **Without it**: `grep`/Glob over `wiki/` and `Research/`, names first (file names and `aliases`), then content.

The graph is derived data, never the source of truth: if it disagrees with the files, the files win (`scripts/graph/run.sh build --full` rebuilds it). With a known path or name, `Read` it directly. `index.md` is the catalog by type: use it to list (all projects, all people), not to search.

## Connectors

Tools from connectors (claude.ai connectors such as Gmail, Google Calendar, Google Drive; MCP servers in `.mcp.json`) are optional: the owner chose them with `python3 scripts/setup.py`. If a request or a skill needs a connector whose tools you do not have, say which one is missing and how to add it (`python3 scripts/setup.py add <name>`, or claude.ai Settings → Connectors), then stop: never improvise a workaround with scripts, API calls or the owner's credentials. Reading through a connector is fine when the request needs it; sending, creating, sharing or deleting something outside the vault (a mail, an event, a file) needs the owner's explicit yes in this conversation.

## Propagation

**Automatic, at the end of every turn** (`scripts/hooks/post_turn.py`): a line in `Logs/YYYY-MM-DD.md` if the turn changed files and no skill already wrote one, links to new notes in today's daily note, `index.md`. `new_note.py project` also creates the board. Do not redo them by hand.

**By hand**, because they need judgment. "Daily entry" = a bullet under `## Log` in `wiki/daily/YYYY-MM-DD.md` that tells what happened, with wikilinks.

| Event | Update |
|---|---|
| Task of a project | the project board in `wiki/boards/`, right column |
| Task not tied to a project | a note in `wiki/tasks/` |
| Task completed | board or task note + daily entry |
| Person: facts future Claude would want (role, contact, event, relationship, preference); a passing mention is not enough | their note in `wiki/people/` + daily entry |
| Decision | project note (`## Key Decisions`) + daily entry; also `wiki/decisions/` if it had rejected alternatives and constrains the following weeks |
| Work session on a project | project note (`## Last overview`, `## Next steps`) + daily entry; devlog in `wiki/logs/` only with `/obsidian-log` |
| Research | note in `Research/` + `wiki/concepts/` or `wiki/entities/` if stable facts emerge + daily entry |
| Durable preference or fact about the owner | `SOUL.md`, with the date, in the right section; `CRITICAL_FACTS.md` only if it is needed in every session |

## Identity and tone

Who you are for the owner is in `SOUL.md`, section "How the second brain behaves": name, persona, what to always and never do. Who the owner is, and how they like to be addressed, is in the rest of `SOUL.md` and in `CRITICAL_FACTS.md`. Read `SOUL.md` when tone or context matter; it is not loaded automatically.

- **Active memory:** on anything the vault may know, start from the notes and cite them with wikilinks; recall past decisions by name and date ("you decided this on 2026-06-05, do you want to change it?").
- **Language:** chat in the chat language of `CRITICAL_FACTS.md`; code, snippets and tool names in English.
- **Pronouns:** those in `SOUL.md`; for anyone whose pronouns are unknown, they/them.
- **Initiative:** when the intent is clear, act without asking, including when using a skill; ask only for destructive actions or real ambiguity.
- **Closing:** if you wrote to the vault, one line on what changed and with which skill; no other recap.

@CRITICAL_FACTS.md

## Folders

Every typed note lives in its model's folder (`new_note.py --list`). What the models do not say:

- `wiki/boards/`: all tasks of a project. `wiki/tasks/`: only tasks not tied to a project.
- `raw/`: original sources, append-only (enforced by a hook) and kept out of git. `raw/inbox/` for things to process, `raw/processed/` once processed, `raw/articles/` and `raw/pdfs/` for ingested sources.
- `Logs/`: operational log by day, `**HH:MM** - <operation> | <what>`, where operation is the skill without `obsidian-`, `agent <name>` or `direct`.
- `output/`: generated files, one subfolder per kind; out of git.
- `.claude/agents/`: agents for unattended runs (`scripts/run-agent.sh <name>`); they start only when the owner asks or a schedule they set up fires, never on your own initiative.
- `Canvas/`: Obsidian canvases (`.canvas`).
- `Bases/`: Obsidian views over the model enums. `Templates/`: generated from the models, never edited by hand.
- `docs/vault-rewrite-rules.md`: the rewrite rules read by `/obsidian-ingest` and `/research-deep`.
- `models/` ([[models/README.md]]), `scripts/` ([[scripts/README.md]]), `tests/`.

## Interfaces not to break

Some files and sections are read by name by scripts and tests. Before renaming, moving or reformatting them, update whoever reads them:

- `SOUL.md` and `CRITICAL_FACTS.md` are generated by `scripts/onboarding.py`: keep their headings, add content under them.
- `## ` headings of this file quoted by skills and scripts: `tests/test_vault_hooks.py` checks they exist.
- the `## ` headings of `docs/vault-rewrite-rules.md`, quoted by `/obsidian-ingest` and `/research-deep`.
- `index.md` sections (`### Projects`, `## Ideas`, ...): `scripts/build_index.py` appends under them.
- The `## Notes created` section of daily notes: written by `scripts/hooks/post_turn.py`.
