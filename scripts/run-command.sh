#!/bin/bash
# run-command.sh - run a skill of .claude/skills/ unattended (cron), e.g. a weekly review.
#
# Usage: scripts/run-command.sh <skill-name> [argument] [--prompt "<extra constraint>"]
#
# The skill body is sent as the prompt, with $ARGUMENTS replaced by the argument. The run cannot ask
# questions, so the prompt says to take the most reasonable choice and end with a short report.

set -uo pipefail
RUNNER=run-command
source "$(dirname "$0")/lib.sh"

NAME=""; ARG=""; EXTRA=""
while [[ $# -gt 0 ]]; do
    case "$1" in
        --prompt) [[ $# -lt 2 ]] && { echo "--prompt needs a value" >&2; exit 1; }; EXTRA="$2"; shift 2 ;;
        -*) echo "Unknown option: $1" >&2; exit 1 ;;
        *) if [[ -z "$NAME" ]]; then NAME="$1"; else ARG="$1"; fi; shift ;;
    esac
done
[[ -z "$NAME" ]] && { echo "Usage: run-command.sh <skill-name> [argument] [--prompt <text>]" >&2; exit 1; }
SKILL="$VAULT/.claude/skills/$NAME/SKILL.md"
[[ -f "$SKILL" ]] || { log "ERROR: no skill .claude/skills/$NAME/SKILL.md"; exit 1; }

BODY=$(awk 'BEGIN{fm=0} /^---[[:space:]]*$/ && fm<2 {fm++; next} fm>=2{print}' "$SKILL")
BODY="${BODY//\$ARGUMENTS/$ARG}"
PROMPT="You are in this second brain vault ($VAULT). Follow EXACTLY these skill instructions (/$NAME${ARG:+ $ARG}):

$BODY

---
This is a scheduled, unattended run: you cannot ask clarifying questions, take the most reasonable choice. End your reply with a short report (plain Markdown, under 1500 characters) of what was done or written in the vault: it is the only text that gets saved and forwarded."
[[ -n "$EXTRA" ]] && PROMPT="$PROMPT

---
Extra constraint for this scheduled run:
$EXTRA"

run_claude "$NAME" --dangerously-skip-permissions "$PROMPT"
