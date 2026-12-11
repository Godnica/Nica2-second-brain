#!/usr/bin/env bash
# install.sh - optional graph layer: hybrid (lexical + semantic) search over the vault as an MCP server.
#
# What it does, in order (safe to re-run):
#   1. creates scripts/graph/.venv and installs scripts/graph/requirements.txt
#   2. checks Ollama and pulls the embedding model (without Ollama, search is lexical only)
#   3. builds scripts/graph/graph.db from the vault (derived data, out of git, rebuildable)
#   4. registers the MCP server "second-brain-graph" in .mcp.json (out of git: it holds local paths)
# After it: restart Claude Code in the vault and approve the project MCP server when asked.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
GRAPH="$ROOT/scripts/graph"
MODEL="${SECOND_BRAIN_EMBED_MODEL:-mxbai-embed-large}"

python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || { echo "Python 3.10+ is required" >&2; exit 1; }

echo "==> 1/4 virtualenv and packages"
[[ -d "$GRAPH/.venv" ]] || python3 -m venv "$GRAPH/.venv"
"$GRAPH/.venv/bin/pip" install -q --upgrade pip
"$GRAPH/.venv/bin/pip" install -q -r "$GRAPH/requirements.txt"

echo "==> 2/4 Ollama and the embedding model ($MODEL)"
if command -v ollama >/dev/null 2>&1 && curl -sf "${OLLAMA_URL:-http://localhost:11434}/api/tags" >/dev/null; then
    ollama pull "$MODEL"
else
    echo "    Ollama is not installed or not running: search will be lexical only."
    echo "    Install it from https://ollama.com, start it, then re-run this script to add semantic search."
fi

echo "==> 3/4 building the graph (embeddings can take a few minutes on a large vault)"
"$GRAPH/run.sh" build --full

echo "==> 4/4 registering the MCP server in .mcp.json"
"$GRAPH/.venv/bin/python" - "$ROOT" <<'PY'
import json, sys
from pathlib import Path
root = Path(sys.argv[1])
path = root / ".mcp.json"
data = json.loads(path.read_text()) if path.exists() else {}
data.setdefault("mcpServers", {})["second-brain-graph"] = {
    "command": str(root / "scripts/graph/.venv/bin/python"),
    "args": ["-m", "graph.mcp_server"],
    "env": {"PYTHONPATH": str(root / "scripts"), "SECOND_BRAIN_VAULT": str(root)},
}
path.write_text(json.dumps(data, indent=2) + "\n")
print(f"    {path} updated")
PY

echo "Done. Restart Claude Code in $ROOT and approve 'second-brain-graph' when asked."
echo "The graph refreshes itself after every turn that changes notes; a nightly full rebuild is optional (README, Automation)."
