"""Tests for scripts/run-agent.sh and run-command.sh with a fake `claude` on the PATH (no API calls)."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
FAKE_CLAUDE = """#!/bin/bash
# fake claude: echoes its arguments so the test can see the prompt; FAKE_EXIT sets the exit code
printf '%s\\n' "$@" > "$FAKE_ARGS"
echo "final reply"
exit "${FAKE_EXIT:-0}"
"""


@pytest.fixture
def vault(tmp_path):
    for d in ("scripts", ".claude"):
        shutil.copytree(ROOT / d, tmp_path / d, ignore=shutil.ignore_patterns("__pycache__"))
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "claude").write_text(FAKE_CLAUDE)
    (bin_dir / "claude").chmod(0o755)
    return tmp_path


def run(vault, *args, **env):
    full_env = {**os.environ, "PATH": f"{vault / 'bin'}:{os.environ['PATH']}", "HOME": str(vault),
                "FAKE_ARGS": str(vault / "args.txt"), **env}
    return subprocess.run(["bash", str(vault / "scripts" / args[0]), *args[1:]], capture_output=True, text=True, env=full_env)


def outputs(vault, name):
    return sorted((vault / "output/agents" / name).glob("*.md"))


def test_run_agent_saves_reply_and_enforces_agent(vault):
    r = run(vault, "run-agent.sh", "morning-briefing", "--prompt", "extra")
    assert r.returncode == 0 and "final reply" in r.stdout
    args = (vault / "args.txt").read_text()
    assert "--agent\nmorning-briefing" in args and "extra" in args
    assert outputs(vault, "morning-briefing")[0].read_text() == "final reply\n"
    assert "OK: morning-briefing" in (vault / "output/agents/runs.log").read_text()


def test_run_agent_unknown_and_failure(vault):
    assert run(vault, "run-agent.sh", "nope").returncode == 1
    r = run(vault, "run-agent.sh", "nightly-review", FAKE_EXIT="3")
    assert r.returncode == 3
    assert "failed (exit 3)" in outputs(vault, "nightly-review")[0].read_text()


def test_run_command_sends_skill_body_with_argument(vault):
    r = run(vault, "run-command.sh", "obsidian-review", "weekly")
    assert r.returncode == 0
    args = (vault / "args.txt").read_text()
    assert "Execute `/obsidian-review weekly`" in args and "description:" not in args


def test_notify_command_receives_the_reply(vault):
    (vault / ".env").write_text(f"SECOND_BRAIN_NOTIFY_CMD='cat > {vault}/notified.txt'\n")
    run(vault, "run-agent.sh", "morning-briefing")
    assert (vault / "notified.txt").read_text() == "final reply\n"


@pytest.mark.parametrize("agent", sorted((ROOT / ".claude/agents").glob("*.md")), ids=lambda p: p.stem)
def test_agent_frontmatter(agent):
    fm = yaml.safe_load(agent.read_text(encoding="utf-8").split("---")[1])
    assert fm["name"] == agent.stem and fm["description"] and fm["tools"]
    assert fm["model"] in ("sonnet", "opus", "haiku")
    assert "CRITICAL_FACTS.md" in agent.read_text(encoding="utf-8")
