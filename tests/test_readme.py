"""README.md only promises what exists: scripts, skills, agents, links and anchors."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = (ROOT / "README.md").read_text(encoding="utf-8")


def anchors(text: str) -> set[str]:
    out = set()
    for heading in re.findall(r"^#{1,6} (.+)$", text, re.M):
        slug = re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")
        out.add(slug)
    return out


def test_scripts_mentioned_exist():
    for path in set(re.findall(r"\b(scripts/[\w/.-]+\.(?:py|sh))", README)):
        assert (ROOT / path).is_file(), path


def test_skills_and_agents_mentioned_exist():
    skills = {p.name for p in (ROOT / ".claude/skills").iterdir()}
    for name in set(re.findall(r"`/?((?:obsidian|research)[\w-]*|idea-discovery|json-canvas|onboarding)`", README)):
        assert name in skills, name
    for name in ("morning-briefing", "nightly-review"):
        assert (ROOT / f".claude/agents/{name}.md").is_file()


def test_relative_links_and_anchors_resolve():
    own = anchors(README)
    for target in re.findall(r"\]\(([^)\s]+)\)", README):
        if target.startswith(("http://", "https://")):
            continue
        path, _, anchor = target.partition("#")
        if not path:
            assert anchor in own, target
            continue
        assert (ROOT / path).exists(), target
        if anchor:
            assert anchor in anchors((ROOT / path).read_text(encoding="utf-8")), target


def test_setup_connector_names_exist():
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import setup
    for name in re.findall(r"setup\.py add ([\w-]+)", README):
        assert name in setup.CATALOG, name


def test_no_placeholders_left():
    assert "OWNER/" not in README
