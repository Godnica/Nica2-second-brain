#!/bin/bash
# run-agent.sh - run an agent of .claude/agents/ unattended (cron, or by hand).
#
# Usage: scripts/run-agent.sh <agent-name> [--prompt "<extra input>"]
#
# The agent runs as the session agent (`claude --agent`): the body of its file becomes the system
# prompt and its frontmatter (tools, model) is applied by Claude Code, so an agent can only use the
# tools it declares. Unattended runs cannot answer permission prompts, hence
# --dangerously-skip-permissions: keep each agent's `tools:` as narrow as its job.

set -uo pipefail
RUNNER=run-agent
source "$(dirname "$0")/lib.sh"

NAME=""; EXTRA=""
while [[ $# -gt 0 ]]; do
    case "$1" in
        --prompt) [[ $# -lt 2 ]] && { echo "--prompt needs a value" >&2; exit 1; }; EXTRA="$2"; shift 2 ;;
        -*) echo "Unknown option: $1" >&2; exit 1 ;;
        *) NAME="$1"; shift ;;
    esac
done
[[ -z "$NAME" ]] && { echo "Usage: run-agent.sh <agent-name> [--prompt <text>]" >&2; exit 1; }
[[ -f "$VAULT/.claude/agents/$NAME.md" ]] || { log "ERROR: no agent .claude/agents/$NAME.md"; exit 1; }

PROMPT="You are in this second brain vault ($VAULT). Carry out your task as the $NAME agent, following your instructions."
[[ -n "$EXTRA" ]] && PROMPT="$PROMPT

---
Additional input:
$EXTRA"

run_claude "$NAME" --dangerously-skip-permissions --agent "$NAME" "$PROMPT"
