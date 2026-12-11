# Nica2 second brain

A personal knowledge base that **Claude Code writes and Obsidian shows**. You talk to Claude in this folder: ideas, tasks, people, decisions, links and research become linked Markdown notes. Every note follows a fixed model, and hooks check it before Claude's turn can end, so the vault stays consistent after months of use instead of drifting into a pile of half-structured files.

It is the template of the second brain its author uses every day, with every personal note, key and personal workflow removed. On first run it interviews you and becomes yours.

- **Deterministic structure:** note models, a validator and hooks, in plain Python with no network and no LLM.
- **AI-first notes:** every note opens with a short "For future Claude" preamble and stands on its own when a search retrieves it.
- **Yours, on your disk:** Markdown files in a git repository you own. Connectors (Gmail, Calendar, Drive, GitHub, local graph search) are opt-in.
- **Works in Obsidian:** live tables (Bases) of projects, tasks, people and daily notes, one board per project, graph view.

## How it works

![How the second brain works: you talk to Claude Code; its skills create and edit notes through a deterministic Python engine (models, new_note.py, write guard, end-of-turn validation and bookkeeping) that keeps the Markdown vault consistent; Obsidian shows the same files](docs/how-it-works.svg)

You only talk. Claude Code picks the skill, creates notes from their model, and every write passes the hooks; at the end of the turn a note that breaks its model sends Claude back to fix it (red arrow). The same diagram is an Obsidian canvas: open [docs/how-it-works.canvas](docs/how-it-works.canvas) in the vault.

## Contents

- [How it works](#how-it-works)
- [Why it is deterministic](#why-it-is-deterministic)
- [Requirements](#requirements)
- [Installation](#installation)
- [Connectors and keys](#connectors-and-keys)
- [Everyday use](#everyday-use)
- [Automation (optional)](#automation-optional)
- [Graph search (optional)](#graph-search-optional)
- [Customizing](#customizing)
- [Updating from the template](#updating-from-the-template)
- [Privacy](#privacy)
- [FAQ](#faq)

## Why it is deterministic

A language model forgets rules, improvises field names and invents new statuses. Here the rules do not live in Claude's memory: they live in files that code enforces.

1. **Models** (`models/<type>/`): every note in `wiki/` and `Research/` belongs to a type (project, task, person, concept, decision, idea, daily, review, research, ...). Its `schema.yaml` lists the fields, the allowed values, the required sections and the folder; `template.md` is the mould. A root model, `note`, gives every type the same core: `date`, `type`, `tags`, `ai-first: true`, a first section `## For future Claude`, and no undeclared fields.
2. **Creation from the model:** Claude creates notes with `python3 scripts/new_note.py <type> "<title>"`, never from scratch: folder, file name and frontmatter come from the model.
3. **Hooks** (`.claude/settings.json`), run by Claude Code itself, not by Claude's goodwill:
   - before every write: `Templates/` is read-only, `raw/` is append-only, a new note with a malformed name is refused, a name close to an existing note triggers a duplicate warning;
   - at the end of every turn: **every note the turn changed is validated, and the turn cannot end while one is invalid**. Claude sees the errors and has to fix them (after three failed attempts the turn ends and the problems are reported);
   - then, without asking Claude: a line in `Logs/`, links to new notes in today's daily note, `index.md` refreshed.
4. **Tests** (`tests/`) check the engine itself, and that skills, agents and Obsidian views only use values the models declare.

What a rejected note looks like. A task with an invented status and a missing preamble:

```text
wiki/tasks/Renew passport.md: field status: value 'someday' not allowed (allowed: open, in-progress, waiting, done, cancelled)
wiki/tasks/Renew passport.md: sections: expected first ['For future Claude', 'Next actions'], found ['Notes', 'Next actions']
```

Claude receives exactly this and fixes the note before answering you. Changing a model is a deliberate act with its own migration tool: see [models/README.md](models/README.md). The rules Claude follows in prose are in [CLAUDE.md](CLAUDE.md); the engine is described in [scripts/README.md](scripts/README.md).

## Requirements

| What | Why | Required |
|---|---|---|
| [Claude Code](https://code.claude.com/docs) with a Claude account | the one who writes the vault | yes |
| Python 3.10+ and `pip` | hooks, validator, setup | yes |
| git | history of your vault, change detection in the hooks | yes |
| [Obsidian](https://obsidian.md) 1.9.10 or newer | reading and editing the vault; the Bases views need it (their syntax changed during 1.9) | recommended |
| [Ollama](https://ollama.com) | semantic half of the optional graph search | no |

Linux and macOS are supported. On Windows use WSL.

## Installation

**1. Make your own private copy.** Your vault will hold personal data, so it must not be a public fork. On GitHub, *Use this template* → *Create a new repository* → **Private**, then clone it. Or without GitHub:

```bash
git clone https://github.com/Godnica/Nica2-second-brain.git my-second-brain
```

```bash
cd my-second-brain && git remote remove origin
```

(Then add your own private remote whenever you want a backup.)

**2. Install the Python packages** (only PyYAML and pytest; a virtualenv is fine if you prefer):

```bash
python3 -m pip install -r requirements.txt
```

**3. Run the setup** in a terminal, inside the folder:

```bash
python3 scripts/setup.py
```

It checks the requirements, creates `.env` from `.env.example`, and asks one by one which connectors you want (next section). Everything can be added later: `python3 scripts/setup.py add <name>`. Check the result at any time with `python3 scripts/setup.py status`.

**4. Open the folder in Obsidian:** *Open folder as vault* → the repository folder. Start from the **Welcome** bookmark.

**5. Start Claude Code in the folder:**

```bash
claude
```

Accept the folder as trusted. The first session runs the **onboarding**: a short interview (name, languages, work, projects, how you want the second brain to behave). It writes `SOUL.md` (who you are and how Claude should work with you), `CRITICAL_FACTS.md` (loaded in every session), your person note, and a note plus board for each project. Edit any of them later, in Obsidian or by asking Claude.

**6. Check it works:** `python3 -m pytest -q tests` should pass, and asking Claude "add a task: renew passport by end of month" should create `wiki/tasks/Renew passport.md` or put the task on a board.

## Connectors and keys

Connectors are optional and chosen by you. There are two kinds, and they keep their keys in different places:

| Connector | Kind | Key | Where it is set up |
|---|---|---|---|
| Gmail, Google Calendar, Google Drive (and the other claude.ai connectors) | claude.ai connector | none: you sign in to the service | claude.ai → Settings → Connectors. Claude Code sees them when you are signed in with the same claude.ai account; check with `/mcp` |
| Graph search | local MCP server | none | `python3 scripts/setup.py add graph` (see [Graph search](#graph-search-optional)) |
| GitHub | remote MCP server | personal access token | `python3 scripts/setup.py add github` asks for it with hidden input |
| Any other MCP server | local or remote | depends | `claude mcp add --scope project <name> ...` |

Where each thing ends up, all three files out of git:

- **`.mcp.json`**: the MCP servers of this vault, **keys included**, readable only by you (mode 0600). Keys are written as values rather than `${VAR}` references because variable expansion depends on how Claude Code was started and does not behave the same in the terminal, the desktop app and the IDEs.
- **`.claude/settings.local.json`**: the servers you set up are pre-approved there (`enabledMcpjsonServers`). Claude Code may still ask once for a folder it has never opened.
- **`.env`**: settings for the scripts (notification command, Ollama). Claude Code does not read it, so MCP keys never go there.

`.claude/settings.json` also denies Claude reading `.env` and `.mcp.json`. Paste keys only into `setup.py`, never into the chat.

What uses which connector: `/obsidian-schedule` needs Google Calendar; `/obsidian-ingest` can read Drive documents; Gmail is for questions about your mail and for turning threads into tasks or person notes. When a connector is missing, Claude says which one and how to add it, instead of improvising. Sending, creating or sharing anything outside the vault (a mail, an event, a file) always needs your explicit yes in the conversation.

## Everyday use

Talk normally; the skills below are picked automatically, or you can type them as slash commands.

| You say | What happens | Skill |
|---|---|---|
| "I have an idea: ..." | idea note in `wiki/ideas/`, mentioned in the daily note | `/obsidian-capture` |
| "I need to send the contract by Friday" | task on the right board, priority and due date inferred | `/obsidian-task` |
| "Show me the board of X" / "move Y to done" | board read or updated, overdue items flagged | `/obsidian-board` |
| "I'm starting a project on ..." | project note + board | `/obsidian-project` |
| "Let's turn that idea into a project" | idea promoted with goals and tasks | `/obsidian-graduate` |
| "I met Anna, she now leads design at Acme" | person note created or updated | `/obsidian-person` |
| a bare link, a PDF, "read this" | source ingested; people, entities, concepts and projects rewritten around it | `/obsidian-ingest` |
| "What do we have on X?" | search with context, not just file names | `/obsidian-find` |
| "Research X" | web research with sources, saved in `Research/Web/` | `/research` |
| "Research X and update the vault" | what the vault knows + what the web adds, propagated to the notes | `/research-deep` |
| "We decided to ..." (a decision with alternatives) | decision record in `wiki/decisions/` | `/obsidian-adr` |
| "Tear this plan apart" | the plan checked against your own history | `/obsidian-challenge` |
| "What should I work on next?" | 3-5 candidates from ideas, open questions and research | `idea-discovery` |
| "Log this session" | devlog in `wiki/logs/`, project note updated | `/obsidian-log` |
| "Save what matters from this conversation" | decisions, tasks, people and ideas filed | `/obsidian-save` |
| "Weekly review" | review note from the week's history | `/obsidian-review` |
| "Put it in my calendar on Tuesday at 10" | calendar event, linked from the task | `/obsidian-schedule` |
| "Check the vault" | duplicates, broken links, stale claims, overdue tasks | `/obsidian-health` |
| "Draw this as a canvas" | an Obsidian canvas in `Canvas/` | `json-canvas` |

Edit notes in Obsidian whenever you like. Keep frontmatter values within the model (the Bases show which values exist); if you break a note, the next Claude turn that touches it will have to fix it.

## Automation (optional)

Two agents ship with the vault: **morning-briefing** (open tasks, active projects, yesterday; read-only) and **nightly-review** (reviews the day, updates people mentioned in the daily note, fixes notes that fail their model, reports the rest). Run any agent or skill unattended:

```bash
bash scripts/run-agent.sh morning-briefing
```

```bash
bash scripts/run-command.sh obsidian-review weekly
```

The reply is saved in `output/agents/<name>/`. To also receive it somewhere, set `SECOND_BRAIN_NOTIFY_CMD` in `.env` to a command that reads the reply on stdin (a mail command, an ntfy topic, a script of yours).

To schedule them with cron (briefing, nightly review, weekly review, health check, nightly graph rebuild), each at a time you choose:

```bash
python3 scripts/setup.py cron
```

The jobs go into one marked block of your crontab: `--show` lists it, `--remove` deletes it, nothing else in your crontab is touched. Run each job once by hand first. Cron only fires while the machine is on; [scripts/README.md](scripts/README.md#automation-optional) lists the alternatives (launchd on macOS, desktop app scheduled tasks, an always-on machine).

## Graph search (optional)

Without it, Claude searches the vault with grep: fine for a small vault. With it, a local MCP server indexes every note and board task as a graph (wikilinks and `related-*` fields are the edges) and offers four read-only tools: search by meaning, question answering over the surrounding notes, structured queries ("open tasks of project X") and neighbors of a note.

```bash
bash scripts/graph/install.sh
```

It creates a virtualenv, installs the packages, pulls the embedding model if Ollama is running (otherwise search is word-based only), builds the index and registers the server. The index is derived data, out of git, refreshed in the background after every turn that changes notes, and rebuilt from scratch with `scripts/graph/run.sh build --full`.

## Customizing

- **Who Claude is for you:** edit `SOUL.md`, section "How the second brain behaves" (name, persona, always/never). Re-run the interview with the `onboarding` skill.
- **Rules:** `CLAUDE.md` is the operating manual Claude reads every session. Keep it short: what hooks and tests already enforce does not need repeating there.
- **A new note type or field:** [models/README.md](models/README.md), "Adding a model" and "Changing a model". Existing notes are realigned with a migration that the runner checks for determinism and idempotence.
- **A new skill:** a folder in `.claude/skills/<name>/` with a `SKILL.md`; create notes through `new_note.py` and use only enum values the models declare (a test checks it).
- **A new agent:** copy `.claude/agents/morning-briefing.md` and give it the narrowest `tools:` that does the job; see [scripts/README.md](scripts/README.md#agents-and-unattended-runs).

## Updating from the template

Your vault is a separate repository, so template improvements come in as a merge:

```bash
git remote add template https://github.com/Godnica/Nica2-second-brain.git
```

```bash
git fetch template && git merge template/main
```

Your notes never conflict (they do not exist in the template). Conflicts can appear in files you customized, typically `CLAUDE.md`, skills or models: keep your version or merge by hand, then run `python3 -m pytest -q tests` and `python3 scripts/validate_vault.py --all`.

## Privacy

- Everything stays on your machine and in the git remote you choose. Nothing is sent anywhere except what Claude Code sends to Anthropic to work, what the connectors you enable exchange with their services, and the notification command you configure.
- `SOUL.md`, notes, `raw/` sources and keys are personal: keep the repository of your vault **private**. `raw/`, `output/`, `.env`, `.mcp.json` and `.claude/settings.local.json` are out of git anyway.
- In the template repository, a test (`tests/test_template_clean.py`) fails if a note, `SOUL.md`, a key or a personal path is ever committed. Onboarding switches it off in your copy by deleting `.template-repo`.

## FAQ

**Claude keeps "fixing" a note at the end of the turn.** That is the Stop hook: the note breaks its model. Read the message, or run `python3 scripts/validate_vault.py <file>`.

**Can I write notes by hand?** Yes. Copy a template from `Templates/` (Obsidian's Templates plugin is configured) and keep the fields within the model.

**Which language?** Chosen at onboarding: chat language and note language can differ. Section headings fixed by the models stay in English.

**Do I need Obsidian?** No: the vault is plain Markdown. Obsidian adds the Bases, the graph view and comfortable editing.

**Does it need the internet?** Claude Code does. The engine (models, hooks, validator, graph index with Ollama) runs locally.

**I don't want a hook.** Hooks live in `.claude/settings.json`. Removing the validation hooks removes the guarantee the whole design rests on.

## License

[MIT](LICENSE). The `json-canvas` skill is adapted from [kepano/obsidian-skills](https://github.com/kepano/obsidian-skills), MIT, Copyright (c) 2026 Steph Ango: its license is in [.claude/skills/json-canvas/LICENSE](.claude/skills/json-canvas/LICENSE).
