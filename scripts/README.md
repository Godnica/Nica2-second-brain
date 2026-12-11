# scripts/ — the deterministic engine

Everything here is plain Python (standard library + PyYAML): no network, no LLM. It turns the rules in `CLAUDE.md` into checks that run whether or not Claude remembers them.

## Hooks (`.claude/settings.json`)

| Event | Script | What it does |
|---|---|---|
| `PreToolUse` Write/Edit | `hooks/guard_write.py` | `Templates/` is never edited by hand; `raw/` is append-only; a new note whose name breaks its model's format is denied; one-time warning on names close to an existing note; 15 s per-file lock |
| `PostToolUse` Write/Edit | `hooks/post_write.py` | releases the lock; regenerates `Templates/` when a `models/*/template.md` or `schema.yaml` changes |
| `SessionStart`, `UserPromptSubmit`, `SubagentStart` | `validate_vault.py --mark` | start-of-work marker (time, HEAD, deletions already pending) |
| `SessionStart`, `UserPromptSubmit` | `hooks/onboarding_check.py` | while `SOUL.md` is missing, tells Claude to run the `onboarding` skill first; silent afterwards |
| `UserPromptSubmit` | `hooks/route_hint.py` | message is a bare URL → suggests `/obsidian-ingest` |
| `Stop` | `validate_vault.py --hook`, then `hooks/post_turn.py` | validates the notes changed in the turn (blocks up to 3 times until they are fixed); if they pass: a line in `Logs/`, links to new notes in today's daily, `index.md` refreshed |
| `SubagentStop` | `validate_vault.py --hook` | validates the notes changed by the subagent |

## Agents and unattended runs

Agents live in `.claude/agents/<name>.md`: a frontmatter (`name`, `description`, `tools`, `model`) and a body that becomes the agent's system prompt. Shipped: `morning-briefing` (read-only) and `nightly-review` (fixes only safe gaps, reports the rest).

- `run-agent.sh <agent> [--prompt "<extra input>"]` runs an agent with `claude -p --agent`, so its `tools:` and `model:` are enforced.
- `run-command.sh <skill> [argument] [--prompt "<extra constraint>"]` runs a skill unattended (e.g. `obsidian-review weekly`).
- Both save the final reply in `output/agents/<name>/YYYY-MM-DD-HHMM.md`, log to `output/agents/runs.log`, and pipe the reply to `SECOND_BRAIN_NOTIFY_CMD` if `.env` defines it. Nothing leaves the machine otherwise.

To add an agent: copy `morning-briefing.md`, change `name` and `description`, give it the narrowest `tools:` that does the job (unattended runs skip permission prompts), use `model: sonnet` for reading and summarizing, `opus` for work that writes to the vault, and start the body by reading `CRITICAL_FACTS.md`. Use `status`/`priority` values only from the models: a test checks it.

## Graph layer (optional)

`scripts/graph/` builds `graph.db` (SQLite with FTS5 + sqlite-vec), a graph **derived** from the markdown: nodes are notes and board tasks, edges are wikilinks and `related-*` fields. It is served to Claude by an MCP server with four read-only tools (`graph_search`, `graph_rag`, `graph_query`, `graph_neighbors`). Extraction is deterministic (no LLM); only the semantic half of the search uses a local embedding model through Ollama, and without Ollama search degrades to lexical.

- `graph/install.sh` — venv, packages, Ollama model, first build, `.mcp.json` entry. Safe to re-run.
- `graph/run.sh build --full | --incremental` — rebuild (full builds swap in atomically: readers never see a partial DB). The Stop hook runs an incremental build in the background after every turn that changes notes.
- Settings: `SECOND_BRAIN_EMBED_MODEL` / `SECOND_BRAIN_EMBED_DIM` (change both, then `build --full`), `OLLAMA_URL`.
- Tests: `scripts/graph/.venv/bin/python -m pytest -q tests` (the graph tests are skipped under a Python without the graph packages).

## Setup and connectors

`setup.py` (run it in a terminal, not through Claude: it asks for keys with hidden input) checks the prerequisites, creates `.env` from `.env.example`, and walks through the connector catalog: claude.ai connectors (Gmail, Google Calendar, Google Drive: no key, switched on in the claude.ai account), the local graph search (`graph/install.sh`), remote MCP servers with a key (GitHub). Keys are written into `.mcp.json` (mode 0600) and the chosen servers are pre-approved in `.claude/settings.local.json`; all three files are in `.gitignore`, and `.claude/settings.json` denies Claude reading `.env` and `.mcp.json`. `status` shows what is configured without secrets; `add <name>` / `remove <name>` change one connector. Any MCP server outside the catalog: `claude mcp add --scope project ...`.

## Automation (optional)

`setup.py cron` puts the jobs you choose in your crontab, with the times you choose: `morning-briefing`, `nightly-review`, `weekly-review`, `health-check`, and `graph-rebuild` when the graph layer is installed. They sit in one block between two marker lines that carry the vault's path: re-running replaces the block, `cron --remove` deletes it, `cron --show` lists it, and the rest of your crontab is never touched. Every run goes through `run-agent.sh` / `run-command.sh`, so its reply lands in `output/agents/` and, if `.env` sets it, in `SECOND_BRAIN_NOTIFY_CMD`.

Run each job once by hand before scheduling it: unattended runs use the Claude Code login of your user and cannot answer prompts. Cron only fires while the machine is on and awake; alternatives:

- **macOS:** cron works, but a sleeping Mac skips the job. A launchd agent with `StartCalendarInterval` runs it at wake instead.
- **Claude desktop app:** scheduled tasks run a prompt on your computer while the app is open, e.g. "run `bash scripts/run-agent.sh morning-briefing` in <vault path>".
- **An always-on machine** (home server, small VPS) with a clone of the vault, kept in sync with git: the most reliable, and the one cron was written for.

## Main scripts

- `setup.py` — guided setup of prerequisites, `.env` and connectors; `setup.py cron` for scheduled jobs (`cron_jobs.py`).
- `new_note.py <type> "<title>"` — creates a note from its model (folder, name, frontmatter; for `project` also the board); `--list` shows the types.
- `onboarding.py` — turns the `/onboarding` interview (a JSON of answers) into `SOUL.md`, `CRITICAL_FACTS.md`, the owner's person note and their projects; validates everything on a scratch copy before writing; `example` prints the answers format.
- `validate_vault.py` — validator (`<file>` | `--changed` | `--all`).
- `build_index.py` — syncs `index.md` with the notes on disk (`--check` to compare only).
- `build_templates.py` — `Templates/` from the models (`--check` to compare only).
- `migrate.py` + `migrate_lib.py` — model migrations (see `models/README.md`).
- `vault_health.py` — structural audit for `/obsidian-health` (duplicates, orphans, broken links, overdue tasks, unsourced external figures); `--json` for Claude.
- `note_lib.py` — shared primitives: near-identical names, preamble sentence, model schemas.

Tests: `python3 -m pytest -q tests`.
