"""Tests for scripts/cron_jobs.py: the vault's block is added, replaced and removed without touching the rest."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cron_jobs  # noqa: E402

OTHER = "MAILTO=me\n0 * * * * backup.sh\n"


def test_merge_is_idempotent_and_keeps_other_lines(tmp_path):
    vault = tmp_path / "my vault"
    first = cron_jobs.merge(OTHER, {"morning-briefing": "30 7 * * *"}, vault)
    assert first.startswith(OTHER)
    assert f"cd '{vault}' && bash scripts/run-agent.sh morning-briefing" in first
    again = cron_jobs.merge(first, {"morning-briefing": "0 8 * * 1-5", "weekly-review": "0 18 * * 0"}, vault)
    assert again.count(">>> second-brain") == 1 and "30 7" not in again
    assert cron_jobs.installed(again, vault) == {"morning-briefing": "0 8 * * 1-5", "weekly-review": "0 18 * * 0"}
    assert cron_jobs.strip_block(again, vault) == OTHER
    assert cron_jobs.merge(again, {}, vault) == OTHER


def test_two_vaults_have_separate_blocks(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    both = cron_jobs.merge(cron_jobs.merge("", {"nightly-review": "0 22 * * *"}, a), {"health-check": "0 9 * * 1"}, b)
    assert cron_jobs.installed(both, a) == {"nightly-review": "0 22 * * *"}
    assert cron_jobs.installed(cron_jobs.strip_block(both, b), a) == {"nightly-review": "0 22 * * *"}


def test_bad_schedule_is_refused(tmp_path):
    with pytest.raises(ValueError, match="5-field"):
        cron_jobs.render_block({"morning-briefing": "every day"}, tmp_path)


def test_graph_job_only_with_graph_layer(tmp_path):
    assert "graph-rebuild" not in cron_jobs.available(tmp_path)
    (tmp_path / "scripts/graph/.venv").mkdir(parents=True)
    assert "graph-rebuild" in cron_jobs.available(tmp_path)


def test_jobs_point_to_existing_agents_and_skills():
    for name, (_, cmd, _, _) in cron_jobs.JOBS.items():
        parts = cmd.split()
        assert (ROOT / parts[1]).is_file(), name
        if parts[1].endswith("run-agent.sh"):
            assert (ROOT / ".claude/agents" / f"{parts[2]}.md").is_file()
        if parts[1].endswith("run-command.sh"):
            assert (ROOT / ".claude/skills" / parts[2] / "SKILL.md").is_file()
