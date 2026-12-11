"""Tests for the hooks and scripts that make the CLAUDE.md rules deterministic.

guard_write (raw/, Templates/, duplicates), post_turn (Logs/, daily, index), route_hint, build_index,
new_note, note_lib; plus the alignment between model enums and the values used by Bases/, skills and agents.
"""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts" / "hooks"))

import build_index  # noqa: E402
import guard_write  # noqa: E402
import new_note  # noqa: E402
import note_lib  # noqa: E402
import post_turn  # noqa: E402
import route_hint  # noqa: E402

DAY = datetime.date(2026, 11, 4)
NOW = datetime.datetime(2026, 11, 4, 17, 5)

PERSON = """---
date: 2026-11-01
type: person
tags: [person]
ai-first: true
aliases: [Johnny]
---

## For future Claude

John Smith is a test colleague. Second sentence.
"""

INDEX = """# Vault Index

> Last updated: 2026-11-01 (old)

## Wiki

### Projects
- [[wiki/projects/Alpha]] — project alpha

### People
- [[wiki/people/Gone]] — removed person
- [[wiki/people/Old Place]] — moved note

## Ideas

## Meta
- [[CLAUDE.md]] — manual
"""


@pytest.fixture
def vault(tmp_path):
    """Minimal vault with the real models, one person, one project, an index, inside a git repo."""
    shutil.copytree(ROOT / "models", tmp_path / "models", ignore=shutil.ignore_patterns("__pycache__", "migrations"))
    for d in ("wiki/people", "wiki/entities", "wiki/concepts", "wiki/projects", "wiki/ideas", "wiki/daily",
              "wiki/boards", "Logs", "raw/articles", "Templates"):
        (tmp_path / d).mkdir(parents=True)
    (tmp_path / "wiki/people/John Smith.md").write_text(PERSON, encoding="utf-8")
    (tmp_path / "wiki/projects/Alpha.md").write_text(PERSON.replace("person", "project"), encoding="utf-8")
    (tmp_path / "wiki/concepts/Old Place.md").write_text(PERSON.replace("person", "concept"), encoding="utf-8")
    (tmp_path / "index.md").write_text(INDEX, encoding="utf-8")
    (tmp_path / "raw/articles/source.md").write_text("source\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "init"], check=True)
    return tmp_path


# --- note_lib -----------------------------------------------------------------

def test_name_tokens_ignore_accents_parentheses_and_subtitle():
    assert note_lib.name_tokens("Anna (gym)") == ("anna",)
    assert note_lib.name_tokens("Prompt Caching — Cache Hit") == ("prompt", "caching")
    assert note_lib.name_tokens("Città Più") == ("citta", "piu")


def test_similar_notes_prefix_and_alias(vault):
    assert note_lib.similar_notes("wiki/people/John.md", vault) == ["wiki/people/John Smith.md"]
    assert note_lib.similar_notes("wiki/entities/Johnny.md", vault) == ["wiki/people/John Smith.md"]
    assert note_lib.similar_notes("wiki/people/Mario Rossi.md", vault) == []
    assert note_lib.similar_notes("wiki/boards/Alpha.md", vault) == []  # board and project share a name by design


def test_preamble_sentence():
    assert note_lib.preamble_sentence(PERSON) == "John Smith is a test colleague."
    assert note_lib.preamble_sentence("---\na: 1\n---\n\n## For future Claude\n\n<!-- placeholder -->\n") == ""


# --- guard_write --------------------------------------------------------------

def event(tool, path, session="s1"):
    return {"tool_name": tool, "tool_input": {"file_path": str(path)}, "session_id": session}


def test_guard_templates_and_raw(vault):
    assert "Templates/" in guard_write.check(event("Edit", vault / "Templates/Daily.md"), vault)
    assert "append-only" in guard_write.check(event("Edit", vault / "raw/articles/source.md"), vault)
    assert "append-only" in guard_write.check(event("Write", vault / "raw/articles/source.md"), vault)
    assert guard_write.check(event("Write", vault / "raw/articles/new.md"), vault) is None


def test_guard_duplicate_warns_once(vault, tmp_path, monkeypatch):
    monkeypatch.setattr(guard_write, "WARN_DIR", tmp_path / "warn")
    ev = event("Write", vault / "wiki/people/John (colleague).md")
    assert "John Smith" in guard_write.check(ev, vault)
    assert guard_write.check(ev, vault) is None  # repeated: it is intentional
    assert guard_write.check(event("Write", vault / "wiki/people/John Smith.md"), vault) is None  # exists: an update
    assert guard_write.check(event("Write", "/elsewhere/x.md"), vault) is None


def test_guard_name_out_of_format(vault):
    assert "format" in guard_write.check(event("Write", vault / "wiki/people/Mario.md"), vault)
    ev = event("Write", vault / "wiki/logs/session.md")
    ev["tool_input"]["content"] = "---\ntype: devlog\n---\n"
    assert "format" in guard_write.check(ev, vault)
    ev["tool_input"]["content"] = "---\ntype: log\n---\n"  # cumulative log: free name
    assert guard_write.check(ev, vault) is None


def test_guard_lock(tmp_path, monkeypatch):
    monkeypatch.setattr(guard_write, "LOCK_DIR", tmp_path)
    ev = event("Edit", "/x/y.md")
    assert guard_write.acquire_lock(ev) is None
    assert "lock held" in guard_write.acquire_lock(ev)
    assert guard_write.acquire_lock(event("NotebookEdit", "/x/y.md")) is None


# --- route_hint ---------------------------------------------------------------

def test_route_hint_bare_url():
    assert "obsidian-ingest" in route_hint.hint("  https://example.com/article  ")
    assert route_hint.hint("read https://x.com/a and tell me") is None


# --- build_index --------------------------------------------------------------

def test_build_index(vault):
    (vault / "wiki/ideas/New Idea.md").write_text(PERSON.replace("person", "idea"), encoding="utf-8")
    text, changes = build_index.sync(vault, DAY)
    assert "~ wiki/people/Old Place -> wiki/concepts/Old Place" in changes
    assert "- wiki/people/Gone" in changes
    assert "+ wiki/people/John Smith" in changes and "+ wiki/ideas/New Idea" in changes
    assert "[[wiki/people/Gone]]" not in text
    assert "- [[wiki/concepts/Old Place]] — moved note" in text
    assert "## Ideas\n- [[wiki/ideas/New Idea]] — John Smith is a test colleague." in text
    assert "> Last updated: 2026-11-04 (build_index: +2 / -1 / ~1 entries)" in text
    assert "- [[CLAUDE.md]] — manual" in text  # outside catalogued folders: untouched
    (vault / "index.md").write_text(text, encoding="utf-8")
    assert build_index.sync(vault, DAY)[1] == []  # idempotent


def test_shipped_index_is_in_sync():
    """The empty index.md shipped with the template must already match the (empty) vault."""
    assert build_index.sync(ROOT)[1] == [] or any((ROOT / "wiki").rglob("*.md"))


# --- new_note -----------------------------------------------------------------

def test_new_note(vault):
    files = new_note.plan("project", "Beta", vault, day=DAY)
    assert [f for f, _ in files] == ["wiki/projects/Beta.md", "wiki/boards/Beta.md"]
    assert "date: 2026-11-04" in files[0][1] and "{{date}}" not in files[1][1]
    with pytest.raises(ValueError, match="exists"):
        new_note.plan("project", "Alpha", vault)
    with pytest.raises(ValueError, match="near-identical"):
        new_note.plan("person", "John (colleague)", vault)
    assert new_note.plan("person", "John (colleague)", vault, force=True)
    with pytest.raises(ValueError, match="format"):
        new_note.plan("person", "Mario", vault)  # create_title_pattern: last name or context needed
    with pytest.raises(ValueError, match="format"):
        new_note.plan("decision", "No date", vault)
    assert new_note.plan("decision", "2026-11-04 — With date", vault)
    with pytest.raises(ValueError, match="unknown"):
        new_note.plan("nope", "x", vault)


def test_new_note_output_passes_validator(vault):
    """Every note created by new_note.py is valid as soon as it is written (determinism end to end)."""
    import validate_vault
    for model, title in [("project", "Gamma"), ("task", "Do it"), ("person", "Jane Doe"),
                         ("decision", "2026-11-04 — Pick X"), ("daily", "2026-11-04"),
                         ("research", "2026-11-04 - Topic"), ("idea", "Better mornings")]:
        for rel, content in new_note.plan(model, title, vault, day=DAY):
            (vault / rel).parent.mkdir(parents=True, exist_ok=True)
            (vault / rel).write_text(content, encoding="utf-8")
            assert validate_vault.validate_paths([rel], vault) == [], rel


# --- post_turn ----------------------------------------------------------------

def write_transcript(path, tools):
    rows = [{"type": "user", "message": {"content": "old turn"}},
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Skill", "input": {"skill": "old"}}]}},
            {"type": "user", "message": {"content": "do the thing"}}]
    for name, inp in tools:
        rows.append({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": inp}]}})
        rows.append({"type": "user", "message": {"content": [{"type": "tool_result", "content": "ok"}]}})
    path.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    return str(path)


def run_turn(vault, tmp_path, monkeypatch, tools, session="s1"):
    ev = {"session_id": session, "transcript_path": write_transcript(post_turn.validate_vault.MARKER_DIR / f"{session}.jsonl", tools)}
    post_turn.run(ev, vault, NOW)
    return ev


def mark(vault, tmp_path, monkeypatch, session="s1"):
    # marker and transcript outside the vault, or they would count as files changed by the turn
    monkeypatch.setattr(post_turn.validate_vault, "MARKER_DIR", tmp_path.parent / f"{tmp_path.name}-markers")
    post_turn.validate_vault.MARKER_DIR.mkdir(exist_ok=True)
    post_turn.validate_vault.write_marker({"session_id": session}, vault)


def test_post_turn_without_changes_writes_nothing(vault, tmp_path, monkeypatch):
    mark(vault, tmp_path, monkeypatch)
    run_turn(vault, tmp_path, monkeypatch, [])
    assert not (vault / "Logs/2026-11-04.md").exists()


def test_post_turn_log_daily_index(vault, tmp_path, monkeypatch):
    mark(vault, tmp_path, monkeypatch)
    (vault / "wiki/people/Anna Black.md").write_text(PERSON, encoding="utf-8")
    (vault / "wiki/projects/Alpha.md").write_text(PERSON.replace("person", "project") + "\nedit\n", encoding="utf-8")
    run_turn(vault, tmp_path, monkeypatch, [("Skill", {"skill": "obsidian-person"})])
    log = (vault / "Logs/2026-11-04.md").read_text(encoding="utf-8")
    assert log == "**17:05** - person | +[[wiki/people/Anna Black]], [[wiki/projects/Alpha]]\n"
    daily = (vault / "wiki/daily/2026-11-04.md").read_text(encoding="utf-8")
    assert daily.endswith("## Notes created\n\n- [[wiki/people/Anna Black]]\n")
    assert "date: 2026-11-04" in daily and "<!--" not in daily
    assert "[[wiki/people/Anna Black]]" in (vault / "index.md").read_text(encoding="utf-8")
    # second Stop of the same turn (after a validator block): no duplicate line
    run_turn(vault, tmp_path, monkeypatch, [("Skill", {"skill": "obsidian-person"})])
    assert (vault / "Logs/2026-11-04.md").read_text(encoding="utf-8") == log


def test_post_turn_respects_line_written_by_skill(vault, tmp_path, monkeypatch):
    mark(vault, tmp_path, monkeypatch)
    (vault / "wiki/people/Anna Black.md").write_text(PERSON, encoding="utf-8")
    run_turn(vault, tmp_path, monkeypatch, [("Bash", {"command": "echo '**17:00** - x | y' >> Logs/2026-11-04.md"})])
    assert not (vault / "Logs/2026-11-04.md").exists()  # the (simulated) skill did not really write: no line of ours


def test_post_turn_label_and_pending_deletions(vault, tmp_path, monkeypatch):
    (vault / "wiki/concepts/Old Place.md").unlink()  # pending since before the turn
    mark(vault, tmp_path, monkeypatch)
    (vault / "scripts").mkdir()
    (vault / "scripts/new.py").write_text("x = 1\n", encoding="utf-8")
    run_turn(vault, tmp_path, monkeypatch, [("Agent", {"subagent_type": "morning-briefing"})])
    assert (vault / "Logs/2026-11-04.md").read_text(encoding="utf-8") == "**17:05** - agent morning-briefing | +scripts/new.py\n"


def test_post_turn_commit_in_turn_does_not_claim_old_work(vault, tmp_path, monkeypatch):
    old = vault / "wiki/people/Anna Black.md"
    old.write_text(PERSON, encoding="utf-8")
    os.utime(old, (1_000_000_000, 1_000_000_000))  # created days ago, never committed
    mark(vault, tmp_path, monkeypatch)
    subprocess.run(["git", "-C", str(vault), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(vault), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "c"], check=True)
    run_turn(vault, tmp_path, monkeypatch, [("Bash", {"command": "git commit"})])
    assert not (vault / "Logs/2026-11-04.md").exists()
    assert not (vault / "wiki/daily/2026-11-04.md").exists()


def test_wrote_logs():
    assert post_turn.wrote_logs([{"type": "assistant", "message": {"content": [
        {"type": "tool_use", "name": "Edit", "input": {"file_path": "/v/Logs/2026-11-04.md"}}]}}])
    assert not post_turn.wrote_logs([{"type": "assistant", "message": {"content": [
        {"type": "tool_use", "name": "Bash", "input": {"command": "tail -3 Logs/2026-11-04.md"}}]}}])


# --- Model enums vs Bases/, skills, agents ------------------------------------

def model_enums(field):
    values = set()
    for schema in (ROOT / "models").glob("*/schema.yaml"):
        spec = ((yaml.safe_load(schema.read_text(encoding="utf-8")) or {}).get("fields") or {}).get(field) or {}
        values |= set(spec.get("enum") or [])
    return values


@pytest.mark.parametrize("field", ["status", "priority"])
def test_enum_values_used_exist_in_models(field):
    allowed = model_enums(field)
    found = {}
    for path in [*(ROOT / "Bases").glob("*.base"), *(ROOT / ".claude/skills").glob("*/SKILL.md"),
                 *(ROOT / ".claude/agents").glob("*.md")]:
        text = path.read_text(encoding="utf-8")
        for v in re.findall(rf"\b{field}[ \t]*(?:==|!=|:)[ \t]*\"?([a-z][a-z-]*)\"?", text):
            if v not in allowed:
                found.setdefault(path.relative_to(ROOT).as_posix(), set()).add(v)
    assert found == {}, f"{field} values missing from the model enums: {found}"


# --- CLAUDE.md headings quoted by skills, agents and scripts ------------------

def test_quoted_claude_md_headings_exist():
    """A line naming CLAUDE.md and quoting a heading ("Propagation") must find that heading."""
    claude_md = ROOT / "CLAUDE.md"
    if not claude_md.is_file():
        pytest.skip("CLAUDE.md not written yet")
    # a line may also quote a heading of a docs/ page it links (e.g. docs/vault-rewrite-rules.md)
    heads = [l[3:].strip() for f in [claude_md, *(ROOT / "docs").glob("*.md")]
             for l in f.read_text(encoding="utf-8").splitlines() if l.startswith("## ")]
    files = [*(ROOT / ".claude/skills").glob("*/SKILL.md"), *(ROOT / ".claude/agents").glob("*.md"),
             *(ROOT / "models").glob("*/schema.yaml"),
             *(p for p in (ROOT / "scripts").rglob("*") if p.suffix in (".sh", ".py", ".md") and ".venv" not in p.parts)]
    missing = []
    for path in files:
        for n, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if "CLAUDE.md" not in line:
                continue
            for quoted in re.findall(r'"([A-Z][^"]{2,80})"', line):
                if ".md" not in quoted and not any(h.startswith(quoted) for h in heads):
                    missing.append(f"{path.relative_to(ROOT)}:{n}: {quoted!r}")
    assert missing == [], f"CLAUDE.md headings quoted but missing: {missing}"


# --- vault_health: external claims --------------------------------------------

def test_unsourced_claims():
    import vault_health
    note = {"content": "---\nsources: [\"https://a\", \"https://b\"]\n---\n# Title 30%\n"
                       "- Mem0 raised $24M (as of 2026-04, https://x.com)\n- Grew by 40% last year\n",
            "has_frontmatter": True, "frontmatter": 'sources: ["https://a", "https://b"]'}
    issues = vault_health.check_unsourced_claims({"wiki/entities/X.md": note, "wiki/people/Y.md": note})
    assert [i["files"] for i in issues] == [["wiki/entities/X.md"]]
    assert issues[0]["message"].startswith("1 lines") and "40%" in issues[0]["message"]
    single = dict(note, frontmatter='sources: ["https://a"]',
                  content=note["content"].replace("last year", "in 2025"))
    assert vault_health.check_unsourced_claims({"wiki/entities/X.md": single}) == []


def test_skills_use_new_note_types_that_exist():
    """Every `new_note.py <type>` quoted by a skill names a real model."""
    types = set(note_lib.load_schemas(ROOT))
    used = {m for p in (ROOT / ".claude/skills").glob("*/SKILL.md")
            for m in re.findall(r"new_note\.py ([a-z-]+) ", p.read_text(encoding="utf-8"))}
    assert used and used <= types, used - types


def test_post_turn_refreshes_graph_only_when_installed(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "scripts" / "hooks"))
    import post_turn
    calls = []
    monkeypatch.setattr(post_turn.subprocess, "Popen", lambda *a, **k: calls.append(a[0]))
    assert post_turn.refresh_graph(tmp_path) is False and calls == []
    graph = tmp_path / "scripts" / "graph"
    (graph / ".venv").mkdir(parents=True)
    (graph / "graph.db").write_bytes(b"")
    assert post_turn.refresh_graph(tmp_path) is True
    assert calls[0][-2:] == ["build", "--incremental"]
