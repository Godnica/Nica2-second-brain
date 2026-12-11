#!/usr/bin/env python3
"""Interactive setup: prerequisites, .env, and the connectors (MCP servers) the owner chooses.

    python3 scripts/setup.py            guided setup (safe to re-run)
    python3 scripts/setup.py status     what is configured, without showing any secret
    python3 scripts/setup.py add <name> add one connector of the catalog (e.g. github)
    python3 scripts/setup.py remove <name>
    python3 scripts/setup.py cron [--show | --remove]   optional scheduled jobs (scripts/cron_jobs.py)

Where things go (all three files are in .gitignore):
- .env: settings for the scripts (notifications, Ollama). Claude Code does not read it.
- .mcp.json: local and remote MCP servers of this vault, keys included, readable only by you (0600).
  Keys are written as values, not ${VAR}: variable expansion depends on the shell that started
  Claude Code and does not work the same in the terminal, the desktop app and the IDEs.
- .claude/settings.local.json: `enabledMcpjsonServers`, so the servers you chose here start without
  asking for approval again.
claude.ai connectors (Gmail, Google Calendar, Google Drive, ...) need no key: they are switched on
in your claude.ai account and Claude Code sees them when you are signed in with that account.
"""
from __future__ import annotations

import getpass
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MCP_FILE = ".mcp.json"
LOCAL_SETTINGS = ".claude/settings.local.json"

CLAUDE_AI_STEPS = ("On claude.ai: Settings → Connectors → find it → Connect, and sign in to the service. "
                   "Then in Claude Code (signed in with the same claude.ai account) run /mcp: it is listed "
                   "as 'claude.ai <name>'.")

# kind: "claude.ai" (instructions only), "script" (runs an installer), "http" (remote server + key)
CATALOG = {
    "google-calendar": {"kind": "claude.ai", "label": "Google Calendar",
                        "why": "/obsidian-schedule creates and moves events from tasks; briefings can read your day"},
    "gmail": {"kind": "claude.ai", "label": "Gmail",
              "why": "ask about threads, turn mails into tasks or person notes (Claude never sends mail on its own)"},
    "google-drive": {"kind": "claude.ai", "label": "Google Drive",
                     "why": "/obsidian-ingest can read Docs and PDFs from your Drive"},
    "graph": {"kind": "script", "label": "Graph search (local)", "script": "scripts/graph/install.sh",
              "why": "search by meaning over the whole vault; runs on your machine (Python + optional Ollama)"},
    "github": {"kind": "http", "label": "GitHub", "url": "https://api.githubcopilot.com/mcp/",
               "key": "GitHub personal access token",
               "key_help": "github.com → Settings → Developer settings → Fine-grained tokens; give it read access "
                           "to the repositories you want Claude to see",
               "why": "issues, pull requests and code of your repositories, for project notes and devlogs"},
}


# --- Files ------------------------------------------------------------------------------------------

def _read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write_private_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(data, indent=2) + "\n")
    os.replace(tmp, path)
    os.chmod(path, 0o600)


def ensure_env(root: Path = ROOT) -> bool:
    """Copies .env.example to .env (0600) if .env is missing. True if it created it."""
    env = root / ".env"
    if env.exists():
        return False
    shutil.copyfile(root / ".env.example", env)
    os.chmod(env, 0o600)
    return True


def add_server(name: str, config: dict, root: Path = ROOT) -> None:
    """Adds or replaces an MCP server in .mcp.json and pre-approves it in settings.local.json."""
    mcp = _read_json(root / MCP_FILE)
    mcp.setdefault("mcpServers", {})[name] = config
    _write_private_json(root / MCP_FILE, mcp)
    settings = _read_json(root / LOCAL_SETTINGS)
    enabled = settings.setdefault("enabledMcpjsonServers", [])
    if name not in enabled:
        enabled.append(name)
    _write_private_json(root / LOCAL_SETTINGS, settings)


def remove_server(name: str, root: Path = ROOT) -> bool:
    mcp = _read_json(root / MCP_FILE)
    found = mcp.get("mcpServers", {}).pop(name, None) is not None
    if found:
        _write_private_json(root / MCP_FILE, mcp)
    settings = _read_json(root / LOCAL_SETTINGS)
    if name in settings.get("enabledMcpjsonServers", []):
        settings["enabledMcpjsonServers"].remove(name)
        _write_private_json(root / LOCAL_SETTINGS, settings)
    return found


GRAPH_ENV_KEYS = ("OLLAMA_URL", "SECOND_BRAIN_EMBED_MODEL", "SECOND_BRAIN_EMBED_DIM")


def read_env(root: Path = ROOT) -> dict[str, str]:
    """KEY=value lines of .env (comments and empty values skipped, surrounding quotes removed)."""
    out = {}
    try:
        lines = (root / ".env").read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        key, sep, value = line.partition("=")
        value = value.strip().strip("'\"")
        if sep and not key.strip().startswith("#") and value:
            out[key.strip()] = value
    return out


def graph_config(root: Path = ROOT) -> dict:
    """The MCP server does not see .env: the graph settings found there are copied into its env."""
    env = {"PYTHONPATH": str(root / "scripts"), "SECOND_BRAIN_VAULT": str(root)}
    env.update({k: v for k, v in read_env(root).items() if k in GRAPH_ENV_KEYS})
    return {"command": str(root / "scripts/graph/.venv/bin/python"), "args": ["-m", "graph.mcp_server"], "env": env}


def http_config(entry: dict, key: str) -> dict:
    return {"type": "http", "url": entry["url"], "headers": {"Authorization": f"Bearer {key}"}}


# --- Checks -----------------------------------------------------------------------------------------

def prerequisites() -> list[tuple[str, bool, str]]:
    """(what, ok, how to fix). Required: Python 3.10+, PyYAML, git, Claude Code. Optional: Ollama, Obsidian."""
    try:
        import yaml  # noqa: F401
        has_yaml = True
    except ImportError:
        has_yaml = False
    return [
        ("Python 3.10+", sys.version_info >= (3, 10), "install Python 3.10 or newer"),
        ("PyYAML", has_yaml, "python3 -m pip install -r requirements.txt"),
        ("git", shutil.which("git") is not None, "install git"),
        ("Claude Code (claude)", shutil.which("claude") is not None, "see https://code.claude.com/docs"),
        ("Ollama (optional, graph search)", shutil.which("ollama") is not None, "https://ollama.com"),
    ]


def status(root: Path = ROOT) -> list[str]:
    servers = _read_json(root / MCP_FILE).get("mcpServers", {})
    enabled = _read_json(root / LOCAL_SETTINGS).get("enabledMcpjsonServers", [])
    lines = [f".env: {'present' if (root / '.env').exists() else 'missing (python3 scripts/setup.py creates it)'}"]
    if not servers:
        lines.append("MCP servers in .mcp.json: none")
    for name, cfg in sorted(servers.items()):
        where = cfg.get("url") or cfg.get("command", "?")
        lines.append(f"MCP server {name}: {cfg.get('type', 'stdio')} {where}"
                     f"{'' if name in enabled else ' (not pre-approved: Claude Code will ask)'}")
    graph = root / "scripts/graph"
    if (graph / ".venv").is_dir():
        lines.append(f"graph layer: installed, index {'built' if (graph / 'graph.db').exists() else 'not built'}")
    lines.append("claude.ai connectors (Gmail, Calendar, Drive, ...): check with /mcp inside Claude Code")
    return lines


# --- Interactive ------------------------------------------------------------------------------------

def _ask(question: str, default: bool = False) -> bool:
    answer = input(f"{question} [{'Y/n' if default else 'y/N'}] ").strip().lower()
    return default if not answer else answer.startswith("y")


def add(name: str, root: Path = ROOT) -> int:
    entry = CATALOG.get(name)
    if entry is None:
        print(f"Unknown connector '{name}'. Catalog: {', '.join(CATALOG)}. For any other MCP server: "
              f"claude mcp add --scope project <name> ... (it writes to .mcp.json)")
        return 1
    if entry["kind"] == "claude.ai":
        print(f"{entry['label']}: no key needed. {CLAUDE_AI_STEPS}")
        return 0
    if entry["kind"] == "script":
        return subprocess.call(["bash", str(root / entry["script"])])
    print(f"{entry['label']} needs a {entry['key']}: {entry['key_help']}.")
    key = getpass.getpass(f"Paste the {entry['key']} (input hidden, empty to skip): ").strip()
    if not key:
        print("Skipped.")
        return 0
    add_server(name, http_config(entry, key), root)
    print(f"{entry['label']} added to {MCP_FILE} (readable only by you). Restart Claude Code, approve it if asked, and check with /mcp.")
    return 0


def wizard(root: Path = ROOT) -> int:
    print("== Prerequisites")
    missing = False
    for what, ok, fix in prerequisites():
        print(f"  {'ok ' if ok else '-- '} {what}{'' if ok else f'  → {fix}'}")
        missing |= not ok and "optional" not in what
    if missing:
        print("Fix the required items above, then run this again.")
        return 1
    print("\n== Settings")
    print("  .env created from .env.example" if ensure_env(root) else "  .env already present, left as is")
    print("\n== Connectors: say yes only to what you will use; you can add the others later with "
          "`python3 scripts/setup.py add <name>`")
    for name, entry in CATALOG.items():
        print(f"\n  {entry['label']} ({name}): {entry['why']}")
        if _ask("  Set it up now?"):
            add(name, root)
    print("\n== Done\n  " + "\n  ".join(status(root)))
    print("\nNext: open this folder in Claude Code (`claude`); the first session starts the onboarding.")
    print("Later, if you want scheduled briefings and reviews: python3 scripts/setup.py cron")
    return 0


def main(argv: list[str]) -> int:
    if not argv:
        return wizard()
    cmd, args = argv[0], argv[1:]
    if cmd == "status":
        print("\n".join(status()))
        return 0
    if cmd == "add" and len(args) == 1:
        return add(args[0])
    if cmd == "add-graph":  # called by scripts/graph/install.sh
        add_server("second-brain-graph", graph_config())
        print(f"    second-brain-graph registered in {MCP_FILE}")
        return 0
    if cmd == "cron":
        import cron_jobs
        return cron_jobs.main(args)
    if cmd == "remove" and len(args) == 1:
        print("removed" if remove_server(args[0]) else f"no server '{args[0]}' in {MCP_FILE}")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (EOFError, KeyboardInterrupt):
        print("\nStopped: what was already confirmed is saved, nothing else changed.")
        sys.exit(130)
