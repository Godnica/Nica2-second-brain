"""Tests for scripts/setup.py: keys land only in private, git-ignored files and never in output."""
import json
import shutil
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import setup  # noqa: E402

KEY = "ghp_TESTKEY123"


def mode(path):
    return stat.S_IMODE(path.stat().st_mode)


def test_ensure_env_copies_example_once(tmp_path):
    shutil.copy(ROOT / ".env.example", tmp_path)
    assert setup.ensure_env(tmp_path) is True and mode(tmp_path / ".env") == 0o600
    (tmp_path / ".env").write_text("X=1\n")
    assert setup.ensure_env(tmp_path) is False and (tmp_path / ".env").read_text() == "X=1\n"


def test_add_and_remove_server(tmp_path):
    (tmp_path / ".mcp.json").write_text(json.dumps({"mcpServers": {"other": {"command": "x"}}}))
    setup.add_server("github", setup.http_config(setup.CATALOG["github"], KEY), tmp_path)
    mcp = json.loads((tmp_path / ".mcp.json").read_text())
    assert set(mcp["mcpServers"]) == {"other", "github"}
    assert mcp["mcpServers"]["github"]["headers"]["Authorization"] == f"Bearer {KEY}"
    assert mode(tmp_path / ".mcp.json") == 0o600
    settings = json.loads((tmp_path / setup.LOCAL_SETTINGS).read_text())
    assert settings["enabledMcpjsonServers"] == ["github"]
    status = "\n".join(setup.status(tmp_path))
    assert "github" in status and KEY not in status
    assert setup.remove_server("github", tmp_path) is True
    assert "github" not in json.loads((tmp_path / ".mcp.json").read_text())["mcpServers"]
    assert json.loads((tmp_path / setup.LOCAL_SETTINGS).read_text())["enabledMcpjsonServers"] == []


def test_graph_config_takes_graph_settings_from_env(tmp_path):
    (tmp_path / ".env").write_text("OLLAMA_URL='http://gpu:11434'\nSECOND_BRAIN_NOTIFY_CMD=x\n# SECOND_BRAIN_EMBED_DIM=1\n")
    env = setup.graph_config(tmp_path)["env"]
    assert env["OLLAMA_URL"] == "http://gpu:11434" and "SECOND_BRAIN_NOTIFY_CMD" not in env
    assert "SECOND_BRAIN_EMBED_DIM" not in env and env["SECOND_BRAIN_VAULT"] == str(tmp_path)


def test_secret_files_are_ignored_and_denied():
    for f in (".env", ".mcp.json", ".claude/settings.local.json"):
        assert subprocess.run(["git", "check-ignore", "-q", f], cwd=ROOT).returncode == 0, f
    assert subprocess.run(["git", "check-ignore", "-q", ".env.example"], cwd=ROOT).returncode == 1
    deny = json.loads((ROOT / ".claude/settings.json").read_text())["permissions"]["deny"]
    assert {"Read(./.env)", "Read(./.mcp.json)"} <= set(deny)


def test_catalog_entries_are_complete():
    for name, e in setup.CATALOG.items():
        assert e["kind"] in ("claude.ai", "script", "http") and e["label"] and e["why"], name
        if e["kind"] == "http":
            assert e["url"].startswith("https://") and e["key"] and e["key_help"]
        if e["kind"] == "script":
            assert (ROOT / e["script"]).is_file()
