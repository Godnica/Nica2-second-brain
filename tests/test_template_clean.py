"""Template repository only (while .template-repo exists): no personal data is tracked in git.

After onboarding the marker is gone and these tests are skipped: a private vault is meant to hold notes.
"""
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(not (ROOT / ".template-repo").exists(), reason="not the template repository")

CONTENT_DIRS = ("wiki/", "Research/", "raw/", "Logs/", "Canvas/", "output/")
FORBIDDEN_FILES = ("SOUL.md", ".env", ".mcp.json", ".claude/settings.local.json")
SECRETS = {
    "GitHub token": r"\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}",
    "Anthropic key": r"sk-ant-[A-Za-z0-9_-]{20,}",
    "OpenAI-style key": r"\bsk-[A-Za-z0-9]{32,}",
    "AWS key": r"\bAKIA[0-9A-Z]{16}\b",
    "Slack token": r"\bxox[abprs]-[A-Za-z0-9-]{10,}",
    "Google API key": r"\bAIza[0-9A-Za-z_-]{35}\b",
    "Telegram bot token": r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b",
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "bearer token": r"Bearer [A-Za-z0-9._-]{30,}",
}
ALLOWED_EMAIL_DOMAINS = ("example.com", "anthropic.com", "users.noreply.github.com")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+\.)+[A-Za-z]{2,}")
HOME_PATH = re.compile(r"(/home/|/Users/|C:\\\\Users\\\\)[A-Za-z0-9._-]+")


def tracked() -> list[str]:
    return subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()


def text_files():
    for rel in tracked():
        try:
            yield rel, (ROOT / rel).read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError, IsADirectoryError):
            continue


def test_no_notes_or_sources_tracked():
    bad = [r for r in tracked() if r.startswith(CONTENT_DIRS) and not r.endswith(".gitkeep")]
    assert bad == [], f"personal content tracked in the template: {bad}"


def test_no_owner_files_tracked():
    assert [r for r in tracked() if r in FORBIDDEN_FILES or r.startswith(".env.") and r != ".env.example"] == []
    assert "Not onboarded yet" in (ROOT / "CRITICAL_FACTS.md").read_text(encoding="utf-8")
    assert "[[" not in (ROOT / "index.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("kind", SECRETS)
def test_no_secrets(kind):
    pattern = re.compile(SECRETS[kind])
    hits = [f"{rel}:{n}" for rel, text in text_files()
            for n, line in enumerate(text.splitlines(), 1) if pattern.search(line)]
    assert hits == [], f"{kind} in {hits}"


def test_no_personal_emails_or_paths():
    hits = []
    for rel, text in text_files():
        for n, line in enumerate(text.splitlines(), 1):
            for m in EMAIL.finditer(line):
                if not m.group(0).lower().endswith(ALLOWED_EMAIL_DOMAINS):
                    hits.append(f"{rel}:{n} {m.group(0)}")
            if HOME_PATH.search(line):
                hits.append(f"{rel}:{n} {HOME_PATH.search(line).group(0)}")
    assert hits == [], hits


def test_onboarding_removes_the_marker():
    assert 'TEMPLATE_MARKER = ".template-repo"' in (ROOT / "scripts/onboarding.py").read_text(encoding="utf-8")
