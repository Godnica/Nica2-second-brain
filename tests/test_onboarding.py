"""Tests for scripts/onboarding.py and hooks/onboarding_check.py: the onboarding output is fixed in shape and valid."""
import copy
import datetime
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts" / "hooks"))

import onboarding  # noqa: E402
import onboarding_check  # noqa: E402
import validate_vault  # noqa: E402

DAY = datetime.date(2026, 12, 11)


@pytest.fixture
def vault(tmp_path):
    shutil.copytree(ROOT / "models", tmp_path / "models", ignore=shutil.ignore_patterns("__pycache__", "migrations"))
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    return tmp_path


def write(vault, files):
    for rel, content in files:
        (vault / rel).parent.mkdir(parents=True, exist_ok=True)
        (vault / rel).write_text(content, encoding="utf-8")


def test_example_generates_valid_files(vault):
    files, skipped = onboarding.plan(onboarding.EXAMPLE, vault, DAY)
    rels = [r for r, _ in files]
    assert rels == ["SOUL.md", "CRITICAL_FACTS.md", "wiki/people/Jane Doe.md",
                    "wiki/projects/Acme Onboarding Redesign.md", "wiki/boards/Acme Onboarding Redesign.md"]
    assert skipped == []
    write(vault, files)
    assert validate_vault.validate_paths([r for r in rels if r.startswith("wiki/")], vault) == []
    soul = dict(files)["SOUL.md"]
    assert soul.index("## For future Claude") < soul.index("## Identity") < soul.index("## How to interact with Jane")
    assert "she/her" in soul and "<!--" not in soul.split("## Life context")[0]
    facts = dict(files)["CRITICAL_FACTS.md"]
    assert "(as of 2026-12-11)" in facts and "[[wiki/people/Jane Doe]]" in facts


def test_minimal_answers(vault):
    files, _ = onboarding.plan({"name": "Prince"}, vault, DAY)
    files = dict(files)
    assert "wiki/people/Prince (owner).md" in files  # single-word name: model needs a second token
    assert "they/them" in files["SOUL.md"] and onboarding.EMPTY in files["SOUL.md"]
    write(vault, files.items())
    assert validate_vault.validate_paths(["wiki/people/Prince (owner).md"], vault) == []


@pytest.mark.parametrize("change,error", [
    (lambda a: a.pop("name"), "name is required"),
    (lambda a: a.update(name="A/B"), "not allowed in a file name"),
    (lambda a: a["projects"][0].update(status="ongoing"), "status 'ongoing' not allowed"),
    (lambda a: a.update(values=[1, 2]), "values: expected a list of strings"),
])
def test_invalid_answers(vault, change, error):
    answers = copy.deepcopy(onboarding.EXAMPLE)
    change(answers)
    with pytest.raises(ValueError, match=error):
        onboarding.plan(answers, vault, DAY)


def test_already_onboarded_needs_force_and_keeps_notes(vault):
    write(vault, onboarding.plan(onboarding.EXAMPLE, vault, DAY)[0])
    with pytest.raises(ValueError, match="already exists"):
        onboarding.plan(onboarding.EXAMPLE, vault, DAY)
    files, skipped = onboarding.plan(onboarding.EXAMPLE, vault, DAY, force=True)
    assert [r for r, _ in files] == ["SOUL.md", "CRITICAL_FACTS.md"]
    assert skipped == ["wiki/people/Jane Doe.md", "wiki/projects/Acme Onboarding Redesign.md"]


def test_cli_dry_run_writes_nothing(tmp_path):
    answers = tmp_path / "a.json"
    answers.write_text(json.dumps({"name": "Zed Test"}), encoding="utf-8")
    if (ROOT / "SOUL.md").exists():
        pytest.skip("this vault is onboarded")
    out = subprocess.run([sys.executable, str(ROOT / "scripts/onboarding.py"), "apply", str(answers), "--dry-run"],
                         capture_output=True, text=True, check=True).stdout
    assert "===== SOUL.md" in out and not (ROOT / "wiki/people/Zed Test.md").exists()


def test_onboarding_hook(tmp_path):
    assert "onboarding" in onboarding_check.context({"hook_event_name": "SessionStart"}, tmp_path)["hookSpecificOutput"]["additionalContext"]
    assert onboarding_check.context({"hook_event_name": "Stop"}, tmp_path) is None
    (tmp_path / "SOUL.md").write_text("x", encoding="utf-8")
    assert onboarding_check.context({"hook_event_name": "SessionStart"}, tmp_path) is None
