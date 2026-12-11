---
name: research
description: Web research with citations, saved as an AI-first dossier in Research/Web. Use when the user asks to research, look up, fact-check or find information on a topic from the open web and does not ask to update the vault around it (that is /research-deep).
---

Execute `/research $ARGUMENTS`:

1. Resolve the topic from the argument. If none, ask which topic to research.

2. Search with the native tools - no external scripts, no API keys:
   - `WebSearch` with 2-4 complementary queries sent in the same turn (definition/overview, latest news, critiques or contrarian views, numbers).
   - `WebFetch` on the 3-6 most authoritative results (official docs, primary sources, papers, repositories) to read the actual content instead of trusting snippets.
   - For scholarly topics, prefer arXiv, PubMed, Semantic Scholar and official project pages.

3. Write the dossier with these sections: Summary, Key Facts, Timeline (if relevant), Key Players (if relevant), Contrarian Views, Open Questions, Sources. Every key fact carries its recency marker ("(as of 2026-10)") and its source URL inline. If coverage is thin, say so in Open Questions and keep sections short - never pad with plausible facts (`CLAUDE.md` "Common writing rules").

4. Create it with `python3 scripts/new_note.py research "YYYY-MM-DD - <topic>"` and fill it following `models/research/template.md` and `schema.yaml`: `topic`, `sources` with every URL used, `confidence`, the `## For future Claude` preamble. Wikilink any person, project, entity or concept of the vault you mention (search for them first).

5. Append one line to `Logs/YYYY-MM-DD.md` (`**HH:MM** - research | <topic> → [[Research/Web/...]]`) and link the note from today's daily note.

6. Show the dossier and the saved path. If the user wants the vault updated around the findings, suggest `/research-deep <topic>`.
