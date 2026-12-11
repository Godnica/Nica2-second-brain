# models/ — typed notes

Every note in `wiki/` and `Research/` is an object of a model in `models/<type>/`. The model, not Claude's memory, decides what a valid note looks like; hooks enforce it on every write and at the end of every turn.

Each model has three files:

- `schema.yaml` — fields, types, enums, required sections, `folder`, `description`; optional `title_pattern` (file-name regex, enforced by the validator), `create_title_pattern` (enforced only when the note is created, by `new_note.py` and the write hook, so older notes are never invalidated) and `title_example` (a valid name, used to check the template);
- `template.md` — the mould every note starts from (`scripts/new_note.py` uses it; `Templates/` is a generated copy for Obsidian);
- `validate.py` — the validator of the type, usually just the shared engine in `models/note/validate.py`, plus rules a schema cannot express (e.g. `daily`: the date must match the file name; `task`: `completed` if and only if `status: done`).

## The root model `note`

Abstract: it is never instantiated, every model extends it. Required on every note: `date`, `type`, `tags` (containing the type), `ai-first: true`, and a first section `## For future Claude`. Optional: `confidence`, `sources`, `updated`, `related-*` (quoted wikilinks `"[[...]]"`). Undeclared fields are rejected; a field whose value is unknown is omitted, never `null` or `TBD`.

If inline claims (`` `confidence: x` ``) have different levels, the frontmatter `confidence` must be `mixed`.

## Enums

Values are lowercase English with hyphens (`status: in-progress`, `priority: high`, `entity-type: ai-model`). The statuses of each type live in its schema. `tests/test_vault_hooks.py` fails if `Bases/`, a skill or an agent uses a `status`/`priority` value no model declares.

## Changing a model

1. Edit `schema.yaml` (and `template.md`: `Templates/` regenerates by itself through the `PostToolUse` hook).
2. Realign existing notes with a migration `models/<type>/migrations/NNN-<slug>.py` exposing `migrate(text, title) -> str` — pure and idempotent, building blocks in `scripts/migrate_lib.py`.
3. Run `python3 scripts/migrate.py <type> <NNN-slug>` (dry-run with diff), then again with `--apply`. The runner rejects a migration that is not deterministic, not idempotent, or that makes any note worse.
4. If you changed an enum, update `Bases/`, skills and agents that filter on it: the test above reminds you.

## Adding a model

Create `models/<name>/` with the three files (copy an existing simple model such as `concept`), set `extends: note` and a `folder`, then run `python3 scripts/validate_vault.py --all`: it checks that the template passes its own validator.
