---
name: obsidian-init
description: Sync index.md with the notes actually on disk and report where CLAUDE.md has drifted from the real vault (folders, skills, agents). Use when the user asks to rebuild or refresh the vault index or catalog, or to check CLAUDE.md against reality. Never rewrites CLAUDE.md.
---

Execute `/obsidian-init`:

`index.md` and `CLAUDE.md` are curated: the descriptions in the index and every rule in CLAUDE.md carry decisions that a regeneration from scratch would lose. This skill syncs, it does not regenerate.

1. **Sync `index.md`.** Run `python3 scripts/build_index.py`. It is deterministic: adds every catalogued note missing from the index (one line from its `## For future Claude` preamble), fixes links to moved notes, drops entries whose note is gone, and stamps `> Last updated:`. The same script already runs at the end of every turn that creates or deletes notes, so here it mostly catches notes made outside Claude (Obsidian, scripts).

2. **Improve the new lines.** For each `+` entry the script printed, read the note: if the preamble sentence is empty or does not say what the note is for, rewrite that index line. Do not touch older descriptions.

3. **CLAUDE.md drift report (read-only).** Compare and list the differences, without editing:
   - folders named in CLAUDE.md vs the folders on disk and the `folder` of each `models/*/schema.yaml`;
   - skills named in CLAUDE.md vs `.claude/skills/*/SKILL.md`;
   - scripts and hooks named in CLAUDE.md vs `scripts/` and `.claude/settings.json`;
   - agents named anywhere in CLAUDE.md or `scripts/` vs `.claude/agents/*.md`.

4. Append a line to `Logs/YYYY-MM-DD.md` (`**HH:MM** - init | index.md: +N / -M entries`) and report: entries added, removed, fixed, and the CLAUDE.md drift list. Ask before applying any change to CLAUDE.md.
