"""The shipped Obsidian config points only to things that exist in the template."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OBS = ROOT / ".obsidian"


def load(name):
    return json.loads((OBS / name).read_text(encoding="utf-8"))


def test_config_paths_exist():
    for item in load("bookmarks.json")["items"]:
        assert (ROOT / item["path"]).is_file(), item["path"]
    daily = load("daily-notes.json")
    assert (ROOT / daily["folder"]).is_dir() and (ROOT / f"{daily['template']}.md").is_file()
    assert (ROOT / load("templates.json")["folder"]).is_dir()
    for group in load("graph.json")["colorGroups"]:
        assert (ROOT / group["query"].removeprefix("path:")).is_dir(), group["query"]
    for folder in load("app.json")["userIgnoreFilters"]:
        assert (ROOT / folder).is_dir(), folder


def test_welcome_mentions_only_real_paths_and_columns():
    text = (ROOT / "Welcome.md").read_text(encoding="utf-8")
    for path in re.findall(r"`((?:wiki|Research|Bases|models|raw|Canvas|Templates|Logs)/[^`<]*)`", text):
        assert (ROOT / path.split(" ")[0]).exists(), path
    board = (ROOT / "models/board/template.md").read_text(encoding="utf-8")
    for column in ("🔴 Urgent", "📋 Backlog", "🔄 In progress", "✅ Done"):
        assert column in text and f"## {column}" in board
    assert "python3 scripts/setup.py" in text
