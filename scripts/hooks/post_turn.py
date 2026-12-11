"""Stop hook: at the end of every turn records in the vault what the turn changed, without relying on Claude.

Runs after validate_vault.py --hook (same command in .claude/settings.json) and uses its marker
(start of the turn: time + HEAD). A turn that changes no vault file leaves no trace.

- Logs/YYYY-MM-DD.md: `**HH:MM** - <skill without obsidian-, "agent <name>" or "direct"> | <files touched>`,
  once per turn, only if the turn did not already write to Logs/ itself (skills have their own format).
- Today's daily note: links to the turn's new notes the daily does not mention yet, under
  "## Notes created" (the daily is created from its model if missing).
- index.md: build_index.py when the turn created or removed notes.
- Optional graph layer: if scripts/graph is installed, an incremental rebuild in the background when notes changed.

Never blocks: errors on stderr, exit 0, empty stdout.
"""
from __future__ import annotations

import datetime
import fcntl
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import build_index  # noqa: E402
import validate_vault  # noqa: E402
from note_lib import ROOT  # noqa: E402

LOCK = Path(tempfile.gettempdir()) / "second-brain-post-turn.lock"
IGNORED_PREFIXES = ("Logs/", ".obsidian/", ".claude/worktrees/")
IGNORED_FILES = ("index.md",)
IGNORED_SUFFIXES = (".pid", ".log", ".jsonl")
NOTE_ROOTS = ("wiki/", "Research/")
NOTES_HEADING = "## Notes created"
MAX_ITEMS = 6
LOGS_WRITE_RE = re.compile(r"(>>?|\btee\b(\s+-a)?)\s*['\"]?[^\s'\"]*Logs/")


# --- What the turn changed ------------------------------------------------------

def changes_since(since: float, head: str | None, root: Path = ROOT, deleted_before: list[str] = ()) -> dict[str, str]:
    """{path: "A" new | "M" modified | "D" removed} for files touched after `since`."""
    out: dict[str, str] = {}
    deleted_before = set(deleted_before)
    entries = validate_vault.git("status", "--porcelain=v1", "-z", "--untracked-files=all", root=root).split("\0")
    i = 0
    while i < len(entries):
        e = entries[i]
        i += 1
        if len(e) < 4:
            continue
        status, rel = e[:2], e[3:]
        if "R" in status or "C" in status:
            i += 1
        if "D" in status:
            if rel not in deleted_before:  # no mtime: counts if it was not already pending at turn start
                out[rel] = "D"
            continue
        try:
            if (root / rel).stat().st_mtime < since - 1:
                continue
        except OSError:
            continue
        out[rel] = "A" if status in ("??", "A ", "AM") else "M"
    if head:
        current = validate_vault.git("rev-parse", "HEAD", root=root).strip()
        if current and current != head:
            diff = validate_vault.git("diff", "--name-status", "--no-renames", f"{head}..{current}", root=root)
            # a commit made during the turn may contain older work: count only what the turn touched
            for line in diff.splitlines():
                status, _, rel = line.partition("\t")
                if not rel or rel in out:
                    continue
                if status == "D":
                    if rel not in deleted_before:
                        out[rel] = "D"
                    continue
                try:
                    if (root / rel).stat().st_mtime < since - 1:
                        continue
                except OSError:
                    continue
                out[rel] = "A" if status == "A" else "M"
    return {r: s for r, s in out.items()
            if not r.startswith(IGNORED_PREFIXES) and r not in IGNORED_FILES and not r.endswith(IGNORED_SUFFIXES)}


def turn_entries(transcript_path: str | None) -> list[dict]:
    """Messages of the last turn: from the last real user prompt onwards."""
    if not transcript_path:
        return []
    try:
        rows = [json.loads(l) for l in Path(transcript_path).read_text(encoding="utf-8").splitlines() if l.strip()]
    except (OSError, ValueError):
        return []
    start = 0
    for i, d in enumerate(rows):
        if d.get("type") != "user" or d.get("isMeta") or d.get("isSidechain"):
            continue
        content = (d.get("message") or {}).get("content")
        if isinstance(content, str) or not any(b.get("type") == "tool_result" for b in content or [] if isinstance(b, dict)):
            start = i
    return rows[start:]


def tool_uses(entries: list[dict]):
    for d in entries:
        if d.get("type") != "assistant":
            continue
        for b in (d.get("message") or {}).get("content") or []:
            if isinstance(b, dict) and b.get("type") == "tool_use":
                yield b.get("name"), b.get("input") or {}


def turn_label(entries: list[dict], event: dict) -> str:
    names = []
    for name, inp in tool_uses(entries):
        if name == "Skill" and inp.get("skill"):
            names.append(inp["skill"].removeprefix("obsidian-"))  # like the lines skills write: "ingest", "adr"
        elif name in ("Agent", "Task") and inp.get("subagent_type"):
            names.append(f"agent {inp['subagent_type']}")
    names = list(dict.fromkeys(names))
    return "+".join(names) or event.get("agent_type") or "direct"


def wrote_logs(entries: list[dict]) -> bool:
    for name, inp in tool_uses(entries):
        if name in ("Write", "Edit") and "/Logs/" in str(inp.get("file_path", "")):
            return True
        if name == "Bash" and LOGS_WRITE_RE.search(str(inp.get("command", ""))):
            return True
    return False


# --- Writes ---------------------------------------------------------------------

def link(rel: str) -> str:
    return f"[[{rel[:-3]}]]" if rel.endswith(".md") and rel.startswith(NOTE_ROOTS) else rel


def log_line(changes: dict[str, str], label: str, now: datetime.datetime) -> str:
    items = [("+" if s == "A" else "-" if s == "D" else "") + link(r)
             for r, s in sorted(changes.items(), key=lambda kv: ("AMD".index(kv[1]), kv[0]))]
    summary = ", ".join(items[:MAX_ITEMS]) + (f" (+{len(items) - MAX_ITEMS} more)" if len(items) > MAX_ITEMS else "")
    return f"**{now:%H:%M}** - {label} | {summary}"


def append_log(line: str, day: datetime.date, root: Path = ROOT) -> None:
    path = root / "Logs" / f"{day.isoformat()}.md"
    path.parent.mkdir(exist_ok=True)
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    sep = "" if not text or text.endswith("\n") else "\n"
    path.write_text(f"{text}{sep}{line}\n", encoding="utf-8")


def new_daily(day: datetime.date, root: Path = ROOT) -> str:
    text = (root / "models" / "daily" / "template.md").read_text(encoding="utf-8").replace("{{date}}", day.isoformat())
    return re.sub(r"<!--.*?-->", f"Daily note for {day.isoformat()}: what happened during the day and the notes "
                  "created, with links to everything involved.", text, count=1, flags=re.S)


def link_in_daily(notes: list[str], day: datetime.date, root: Path = ROOT) -> list[str]:
    """Adds to the daily the links to notes it does not mention yet; returns those added."""
    path = root / "wiki" / "daily" / f"{day.isoformat()}.md"
    text = path.read_text(encoding="utf-8") if path.is_file() else new_daily(day, root)
    missing = []
    for rel in notes:
        stem = rel[:-3].rsplit("/", 1)[-1]
        if f"[[{rel[:-3]}" not in text and f"[[{stem}]]" not in text and f"[[{stem}|" not in text:
            missing.append(rel)
    if not missing:
        return []
    bullets = [f"- {link(r)}" for r in missing]
    lines = text.rstrip("\n").split("\n")
    if NOTES_HEADING in lines:
        end = lines.index(NOTES_HEADING) + 1
        while end < len(lines) and not lines[end].startswith("## "):
            end += 1
        while not lines[end - 1].strip():
            end -= 1
        lines[end:end] = bullets
    else:
        lines += ["", NOTES_HEADING, ""] + bullets
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return missing


# --- Hook -----------------------------------------------------------------------

def run(event: dict, root: Path = ROOT, now: datetime.datetime | None = None) -> None:
    if event.get("agent_id"):
        return  # subagents are recorded by the turn that launched them
    _, marker = validate_vault.read_marker(event)
    if marker is None:
        return
    changes = changes_since(marker["since"], marker.get("head"), root, marker.get("deleted", []))
    if not changes:
        return
    now = now or datetime.datetime.now()
    entries = turn_entries(event.get("transcript_path"))

    state = validate_vault.MARKER_DIR / f"{validate_vault.marker_path(event).stem}.post_turn.json"
    try:
        done = json.loads(state.read_text(encoding="utf-8")).get("since") == marker["since"]
    except (OSError, ValueError):
        done = False
    if not done and not wrote_logs(entries):
        append_log(log_line(changes, turn_label(entries, event), now), now.date(), root)
    state.write_text(json.dumps({"since": marker["since"]}), encoding="utf-8")

    new_notes = [r for r, s in sorted(changes.items())
                 if s == "A" and r.endswith(".md") and r.startswith(NOTE_ROOTS) and not r.startswith("wiki/daily/")]
    if new_notes:
        link_in_daily(new_notes, now.date(), root)
    if any(s in "AD" and r.endswith(".md") and r.startswith(NOTE_ROOTS) for r, s in changes.items()):
        text, edits = build_index.sync(root, now.date())
        if edits:
            (root / "index.md").write_text(text, encoding="utf-8")
    if any(r.endswith(".md") and r.startswith(NOTE_ROOTS + ("docs/",)) for r in changes):
        refresh_graph(root)


def refresh_graph(root: Path = ROOT) -> bool:
    """Incremental graph rebuild, detached: the turn does not wait for embeddings. No-op without the graph layer."""
    graph = root / "scripts" / "graph"
    if not ((graph / ".venv").is_dir() and (graph / "graph.db").is_file()):
        return False
    subprocess.Popen(["bash", str(graph / "run.sh"), "build", "--incremental"], cwd=root,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
    return True


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    try:
        LOCK.touch(exist_ok=True)
        with LOCK.open() as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            run(event)
    except Exception as e:  # recording must never block work
        print(f"post_turn: internal error ({type(e).__name__}: {e})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
