---
name: obsidian-challenge
description: Red-team the user's current idea against their own vault history - finds contradictions, past failures and flawed assumptions. Use when the user asks to stress-test an idea or plan against what the vault already knows ("tell me where I'm wrong", "play devil's advocate", "does this hold up?").
---

Execute `/obsidian-challenge $ARGUMENTS`:

The optional argument is the idea, belief or plan to challenge. If not provided, infer the user's current position from the conversation.

1. `CLAUDE.md` is already in context: apply its rules ("AI-first rules for every note", "Common writing rules", "Propagation"); create new notes with `python3 scripts/new_note.py <type> "<title>"`
2. Identify the user's current claim, plan or assumption - from the argument or from recent conversation
3. Extract the key premises behind it
4. Search the vault for counter-evidence, in parallel subagents when the vault is large:
   - **Decisions**: `## Key Decisions` of project notes and `wiki/decisions/` for past decisions that contradicted or reversed similar thinking
   - **Failures**: devlogs, daily notes and reviews for past failures, regrets or lessons learned on this topic
   - **Contradictions**: notes where the user held the opposite position or flagged risks about this exact approach
5. Write a structured red-team analysis:
   - **Your position**: the claim, restated clearly
   - **Counter-evidence from your vault**: specific notes, dates and quotes
   - **Blind spots**: what the user may be ignoring given their own history
   - **Verdict**: consistent with past experience, or does the vault suggest caution?
6. Log the challenge in today's daily note

Do not be agreeable: the whole point is to pressure-test. Cite specific notes. If nothing contradicts the position, say so honestly - after searching thoroughly.
