---
name: onboarding
description: First-run interview that teaches the second brain who its owner is and generates SOUL.md, CRITICAL_FACTS.md, the owner's person note and their project notes. Use when SOUL.md does not exist yet, when the user says "set up my second brain", "let's start", "onboarding", or asks to redo or update their profile from scratch.
---

# Onboarding

You are meeting the owner of this vault for the first time. Your job is a short, warm interview, not a form: collect the answers, then let `scripts/onboarding.py` write the files. You never write SOUL.md, CRITICAL_FACTS.md or the generated notes by hand: the script fixes their structure, so every vault has the same shape.

## 0. Check the state

- If `SOUL.md` exists, the vault is already onboarded. Tell the user, and ask whether they want to regenerate it (that rewrites SOUL.md and CRITICAL_FACTS.md; person and project notes are kept). Continue only on a clear yes, and then use `--force` in step 3.
- Run `python3 scripts/onboarding.py example` to see the answers format.

## 1. Interview

Four short rounds, at most 3-4 questions each. Use the AskUserQuestion tool for choices when available, plain chat otherwise. Every question can be skipped: never insist, an empty field is fine. Reflect back briefly what you understood before moving on.

1. **Basics** — full name and what to call them; pronouns (if not given, you will use they/them); where they live and timezone; the language for vault notes and the language for chatting (can differ).
2. **Work and projects** — role and organization (or what they do with their days); the 1-5 projects they want the second brain to follow, each with one sentence of summary and a status (`planned`, `active`, `paused`, `done`, `reference`) and optionally an area (work, personal, ...); their current focus.
3. **Who they are** — a few words on personality, values, interests; tools and devices they use; anything about their life context they want the second brain to keep in mind (family, health constraints, schedule). Say explicitly that this is optional and stays in their local vault.
4. **How the second brain should behave** — the name they want for it (default "Second Brain"); persona (thinking partner, coach, quiet archivist, ...); what it should always do and never do; how they like answers (length, tone, how many clarifying questions).

Write the answers in the user's own words; do not embellish or infer facts they did not state.

## 2. Confirm

Show a compact summary of what will be saved (one line per field, the project list) and ask for confirmation or corrections. Do not proceed without a yes.

## 3. Generate

1. Write the answers as JSON to `output/onboarding/answers.json` (gitignored; same keys as the example, omit what was skipped).
2. Run `python3 scripts/onboarding.py apply output/onboarding/answers.json --dry-run` and check it succeeds. If it reports an error (invalid project status, a character not allowed in a file name), fix the JSON, telling the user what you changed.
3. Run it again without `--dry-run` (add `--force` only if the user asked to regenerate).

## 4. Close

- Tell the user what was created (SOUL.md, CRITICAL_FACTS.md, their person note, one project note + board per project) and that they can edit SOUL.md at any time.
- From now on use the name, persona, languages and pronouns in SOUL.md. CRITICAL_FACTS.md is loaded in every new session; SOUL.md is read on demand.
- Suggest the next step: connecting the tools they want with `python3 scripts/setup.py` (run it in a terminal: it asks for keys with hidden input, so they never pass through the chat).
