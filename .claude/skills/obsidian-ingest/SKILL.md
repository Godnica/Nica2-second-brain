---
name: obsidian-ingest
description: Ingest a source into the vault - the vault rewrites itself around new knowledge. Every ingest updates entities, rewrites stale claims, synthesizes new concepts and resolves contradictions. Use when the user shares a URL, video, PDF, article, screenshot or audio to absorb into the vault ("read this", "ingest", a bare link).
---

Execute `/obsidian-ingest $ARGUMENTS`:

The argument is a URL, a file path or pasted text. If there is no argument, ask what to ingest.

1. `CLAUDE.md` is already in context: apply its rules ("AI-first rules for every note", "Common writing rules", "Propagation"); create new notes with `python3 scripts/new_note.py <type> "<title>"`

2. Classify the source before reading all of it:
   - **Article/blog post** - key claims, people, tools, concepts
   - **PDF/document** - structure, findings, recommendations
   - **Transcript (meeting/podcast)** - speakers, decisions, action items, quotes
   - **Video** - metadata, description and transcript (see step 3)
   - **Audio file** (.m4a, .mp3, .wav, .ogg, .webm) - transcribe, identify speakers, extract decisions, tasks, promises
   - **Image/screenshot** (.png, .jpg, .jpeg, .webp) - read the image, extract text and context
   - **Raw text** - classify by content (opinion, technical, narrative) and extract accordingly

3. Read or fetch the full content:
   - **Articles**: `WebFetch` the page.
   - **PDFs**: read the file directly (in pages if it is long).
   - **Google Drive links** (Docs, PDFs): read them through the Google Drive connector; if its tools are not available, say so (`python3 scripts/setup.py add google-drive`) and ask for an export of the file.
   - **Pasted text**: use it as is.
   - **Videos (e.g. YouTube)**: if `yt-dlp` is installed, metadata with `yt-dlp --skip-download --print title --print description --print duration_string --print upload_date --print channel "URL"` and subtitles with `yt-dlp --write-auto-sub --sub-lang en --skip-download -o "/tmp/%(id)s" "URL"` (pick the video's language). One attempt per video, never in a loop. Without `yt-dlp`, or if subtitles are blocked: `https://www.youtube.com/oembed?url=URL&format=json` gives title and channel only - ask the user to paste the description or transcript. Never summarize a video you could not read.
   - **Audio**: transcribe with `whisper "<file>" --model base --output_format txt --output_dir /tmp` if `whisper` is installed (`pip install openai-whisper`); otherwise ask the user for a transcript.
   - **Images**: read them directly: text (OCR), UI and dashboards, whiteboards and diagrams, chat screenshots (messages, people, decisions).

4. Extract and organize:
   - **Entities**: people, companies, tools, projects
   - **Concepts**: ideas, frameworks, methods
   - **Claims**: specific assertions with their evidence, each with date and source
   - **Action items**: anything actionable for the user
   - **Quotes**: notable quotes worth keeping
   For videos and long audio, also write a TL;DR (1-2 sentences) and 3-5 key points.

5. **Plan before touching the filesystem**: follow "Plan before touching the filesystem" in [[docs/vault-rewrite-rules]], based on the extraction of step 4.

6. Save the raw source in `raw/` (immutable - the write hook refuses edits to existing files):
   - `raw/articles/YYYY-MM-DD — Source Title.md` (articles, videos, images, pasted text; PDFs in `raw/pdfs/` next to their summary)
   - frontmatter: `date`, `tags: [source, <type>]`, `source_url`, `source_type`

7. **REWRITE the vault** - the critical step. Do not just create new pages: rewrite existing ones. Find what the vault already has on the source's entities, concepts and projects (`CLAUDE.md` "Searching the vault"), then apply every rule of "Rewrite the vault" in [[docs/vault-rewrite-rules]] (people, entities, concepts, projects, contradictions) - with one subagent per rule when the work is large.

8. Update the structural files and today's daily note: "Update index, log, daily note" in [[docs/vault-rewrite-rules]]. Log line: `**HH:MM** - ingest | Source Title (type) - X created, Y rewritten, Z contradictions resolved`.

9. Report back:
   - source title and type (for videos and audio, TL;DR and key points first)
   - **the plan of step 5** (declared vs actually done - flag any gap)
   - new pages created
   - existing pages rewritten, with what changed
   - contradictions resolved (old claim vs new claim)
   - synthesis pages created

The vault should be DIFFERENT after every ingest, not just bigger. If an ingest only creates new pages and rewrites nothing, it was not deep enough.
