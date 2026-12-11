"""Tests for scripts/validate_vault.py, the engine models/note/validate.py and scripts/migrate_lib.py."""
import importlib.util
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sys.path.insert(0, str(ROOT / "scripts"))
vv = load(ROOT / "scripts" / "validate_vault.py", "validate_vault")
import migrate_lib  # noqa: E402

TASK_OK = """---
date: 2026-10-26
type: task
tags: [task]
ai-first: true
related-people: ["[[Jane Doe]]"]
status: open
priority: high
---

## For future Claude

A test task.

## Next actions
"""


@pytest.fixture
def vault(tmp_path):
    """Minimal vault: real models + validator, inside a git repo."""
    shutil.copytree(ROOT / "models", tmp_path / "models", ignore=shutil.ignore_patterns("__pycache__", "migrations"))
    (tmp_path / "wiki" / "tasks").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "init"], check=True)
    return tmp_path


def problems(vault, name, text):
    path = vault / "wiki" / "tasks" / f"{name}.md"
    path.write_text(text, encoding="utf-8")
    return vv.validate_paths([path.relative_to(vault).as_posix()], vault)


def test_real_models_are_consistent():
    assert vv.check_models(ROOT) == []


def test_valid_note(vault):
    assert problems(vault, "Ok", TASK_OK) == []


@pytest.mark.parametrize("old,new,expected", [
    ("status: open", "status: finished", "field status: value 'finished' not allowed"),
    ('related-people: ["[[Jane Doe]]"]', "related-people: [[Jane Doe]]", "must be a string"),
    ("priority: high", "priority: high\ndue: TBD", "field due: must be a YYYY-MM-DD date"),
    ("priority: high", "priority: high\nextra: 1", "undeclared field: extra"),
    ("A test task.", "A test task (`confidence: certain`).", "inline confidence 'certain' not allowed"),
    ("A test task.", "A test task (`confidence: mixed`).", "inline confidence 'mixed' not allowed"),
    ("tags: [task]", "tags: [todo]", "field tags: must contain 'task'"),
    ("## For future Claude", "## Intro", "sections: expected first"),
    ("priority: high", "priority: high\ncompleted: 2026-10-27", "field completed: only allowed with status done"),
    ("status: open", "status: done", "field completed: required with status done"),
    ("priority: high", "priority: high\ndue: 2026-01-01", "field due: cannot precede date"),
])
def test_errors(vault, old, new, expected):
    errs = problems(vault, "Ko", TASK_OK.replace(old, new))
    assert any(expected in e for e in errs), errs


def test_folder_without_model(vault):
    (vault / "wiki" / "misc").mkdir()
    (vault / "wiki" / "misc" / "x.md").write_text(TASK_OK, encoding="utf-8")
    errs = vv.validate_paths(["wiki/misc/x.md"], vault)
    assert errs and "no model" in errs[0]


def test_changed_since_only_files_touched_after_marker(vault):
    old = vault / "wiki" / "tasks" / "Old.md"
    old.write_text("broken", encoding="utf-8")
    time.sleep(1.1)
    since = time.time()
    new = vault / "wiki" / "tasks" / "New.md"
    new.write_text(TASK_OK, encoding="utf-8")
    assert vv.changed_since(since, None, vault) == ["wiki/tasks/New.md"]


def test_hook_blocks_then_gives_up(vault, monkeypatch, tmp_path_factory, capsys):
    monkeypatch.setattr(vv, "MARKER_DIR", tmp_path_factory.mktemp("markers"))
    event = {"session_id": "s1"}
    vv.write_marker(event, vault)
    (vault / "wiki" / "tasks" / "Ko.md").write_text(TASK_OK.replace("status: open", "status: finished"), encoding="utf-8")
    codes = [vv.run_hook(event, vault) for _ in range(vv.MAX_BLOCKS + 1)]
    assert codes == [2] * vv.MAX_BLOCKS + [0]
    assert "systemMessage" in capsys.readouterr().out


def test_hook_without_changes(vault, monkeypatch, tmp_path_factory):
    monkeypatch.setattr(vv, "MARKER_DIR", tmp_path_factory.mktemp("markers"))
    vv.write_marker({"session_id": "s2"}, vault)
    assert vv.run_hook({"session_id": "s2"}, vault) == 0
    assert vv.run_hook({"session_id": "never-marked"}, vault) == 0


def test_migrate_lib_flow_list_and_set_field():
    assert migrate_lib.flow_list(["[[A]]", "504", "ok"]) == '["[[A]]", "504", ok]'
    text = "---\ntags:\n  - a\n  - b\ndate: 2026-01-01\n---\n"
    assert migrate_lib.set_field(text, "tags", "[a, b]") == "---\ntags: [a, b]\ndate: 2026-01-01\n---\n"
    assert migrate_lib.field_value(text, "tags") == ["a", "b"]


def test_migrate_lib_map_values_is_idempotent():
    text = "---\nstatus: open\n---\n"
    once = migrate_lib.map_values(text, "status", {"open": "in-progress"})
    assert once == "---\nstatus: in-progress\n---\n"
    assert migrate_lib.map_values(once, "status", {"open": "in-progress"}) == once
    with pytest.raises(ValueError, match="chained"):
        migrate_lib.map_values(text, "status", {"open": "done", "done": "closed"})


bt = load(ROOT / "scripts" / "build_templates.py", "build_templates")


def test_templates_in_sync_with_models():
    assert bt.drift(ROOT) == []
    assert bt.template_name("research-deep") == "Research Deep.md"


def test_templates_drift_reported(vault):
    (vault / "scripts").mkdir()
    shutil.copy(ROOT / "scripts" / "build_templates.py", vault / "scripts" / "build_templates.py")
    bt.build(vault)
    assert vv.validate_paths(["Templates/Task.md"], vault) == []
    (vault / "Templates" / "Task.md").write_text("by hand", encoding="utf-8")
    (vault / "Templates" / "Old.md").write_text("x", encoding="utf-8")
    errs = vv.validate_paths(["Templates/Task.md"], vault)
    assert any("Task.md: out of sync" in e for e in errs) and any("Old.md: no matching model" in e for e in errs)


def test_confidence_mixed_when_inline_claims_differ(vault):
    body = TASK_OK + "\nOne `confidence: stated`, two `confidence: high`.\n"
    with_level = body.replace("ai-first: true\n", "ai-first: true\nconfidence: stated\n")
    assert any("use `mixed`" in p for p in problems(vault, "different", with_level))
    assert problems(vault, "mixed", with_level.replace("confidence: stated\n", "confidence: mixed\n", 1)) == []
    assert problems(vault, "none", body) == []  # confidence is optional: missing is not an error
    one_level = TASK_OK.replace("ai-first: true\n", "ai-first: true\nconfidence: high\n") + "\nOne `confidence: high`.\n"
    assert problems(vault, "one", one_level) == []


def test_daily_name_must_match_date(vault):
    (vault / "wiki" / "daily").mkdir()
    daily = "---\ndate: 2026-10-26\ntype: daily\ntags: [daily]\nai-first: true\n---\n\n## For future Claude\n\nA day.\n"
    (vault / "wiki" / "daily" / "2026-10-26.md").write_text(daily, encoding="utf-8")
    (vault / "wiki" / "daily" / "2026-10-27.md").write_text(daily, encoding="utf-8")
    assert vv.validate_paths(["wiki/daily/2026-10-26.md"], vault) == []
    assert any("must match the file name" in e for e in vv.validate_paths(["wiki/daily/2026-10-27.md"], vault))
