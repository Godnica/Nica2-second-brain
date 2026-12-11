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

## Main scripts

- `new_note.py <type> "<title>"` — creates a note from its model (folder, name, frontmatter; for `project` also the board); `--list` shows the types.
- `onboarding.py` — turns the `/onboarding` interview (a JSON of answers) into `SOUL.md`, `CRITICAL_FACTS.md`, the owner's person note and their projects; validates everything on a scratch copy before writing; `example` prints the answers format.
- `validate_vault.py` — validator (`<file>` | `--changed` | `--all`).
- `build_index.py` — syncs `index.md` with the notes on disk (`--check` to compare only).
- `build_templates.py` — `Templates/` from the models (`--check` to compare only).
- `migrate.py` + `migrate_lib.py` — model migrations (see `models/README.md`).
- `vault_health.py` — structural audit for `/obsidian-health` (duplicates, orphans, broken links, overdue tasks, unsourced external figures); `--json` for Claude.
- `note_lib.py` — shared primitives: near-identical names, preamble sentence, model schemas.

Tests: `python3 -m pytest -q tests`.
