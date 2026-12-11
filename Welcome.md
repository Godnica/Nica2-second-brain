# Welcome to your second brain

This vault is written mostly by Claude and read by you in Obsidian. You talk to Claude Code in this folder; it turns what you say, share and decide into linked notes that follow fixed models, and the hooks check every note before a turn can end.

## First steps

1. **Setup** (once, in a terminal, in this folder): `python3 scripts/setup.py` checks what you need and lets you pick the connectors (Gmail, Calendar, Drive, GitHub, graph search).
2. **Onboarding**: start `claude` in this folder. The first session interviews you and writes `SOUL.md` (who you are, how the second brain should behave) and `CRITICAL_FACTS.md`. Edit both whenever you like.
3. **Use it**: talk normally. A few things to try:
   - "I have an idea: ..." → a note in `wiki/ideas/`
   - "I need to ... by Friday" → a task on the right board
   - a bare link → the source is read and the vault rewritten around it
   - "what do we have on X?" → a search with context
   - "log this session" → a devlog of what you worked on

## Where to look in Obsidian

- **Bases** (`Bases/`): live tables of projects, tasks, people and daily notes, with filters on status, priority and due dates.
- **Boards** (`wiki/boards/`): one per project, four columns: 🔴 Urgent, 📋 Backlog, 🔄 In progress, ✅ Done.
- **Daily notes** (`wiki/daily/`): what happened each day, with links to the notes created.
- **Graph view**: projects, people, concepts and research in different colors.
- **`index.md`**: the catalog of every note by type, kept in sync automatically.
- **`Logs/`**: one line per operation, to see what Claude changed and when.

## Folders

| Folder | What is in it |
|---|---|
| `wiki/` | the knowledge: projects, boards, tasks, people, entities, concepts, decisions, ideas, daily notes, devlogs, reviews |
| `Research/` | research dossiers (`Web/`) and vault-aware deep research (`Deep/`) |
| `raw/` | original sources, never edited (out of git) |
| `Canvas/` | Obsidian canvases |
| `Templates/` | generated from `models/`: do not edit by hand |
| `models/`, `scripts/`, `tests/` | the deterministic engine: note models, hooks, validator |

## Rules worth knowing

- Every note has a model (`models/<type>/schema.yaml`): required fields, allowed values, required sections. A note that breaks it blocks Claude's turn until it is fixed, so the vault cannot drift.
- Edit notes in Obsidian freely; keep the frontmatter values within the model (the Bases show which values exist). The next Claude turn that touches a broken note will have to fix it.
- Your vault holds personal data: keep its git repository **private**.

More: `README.md` (installation and how it works), `CLAUDE.md` (the rules Claude follows), `models/README.md` (the models).
