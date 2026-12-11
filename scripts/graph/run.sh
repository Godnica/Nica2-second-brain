#!/usr/bin/env bash
# Run a module of the graph package with the venv interpreter and scripts/ on the path.
# Usage: scripts/graph/run.sh build --full | build --incremental | mcp_server
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
[[ -f "$ROOT/.env" ]] && { set -a; source "$ROOT/.env"; set +a; }
export PYTHONPATH="$ROOT/scripts:${PYTHONPATH:-}"
export SECOND_BRAIN_VAULT="${SECOND_BRAIN_VAULT:-$ROOT}"
exec "$ROOT/scripts/graph/.venv/bin/python" -m "graph.$1" "${@:2}"
