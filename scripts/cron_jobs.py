#!/usr/bin/env python3
"""Optional automation: the scheduled jobs of this vault in the user's crontab.

    python3 scripts/setup.py cron            choose the jobs and their times (safe to re-run)
    python3 scripts/setup.py cron --show     the jobs installed for this vault
    python3 scripts/setup.py cron --remove   take them all out

The jobs live in one block of the crontab, between two marker lines that carry this vault's path:
re-running replaces the block, --remove deletes it, and every other line of the crontab is left as it
is (several vaults can each have their own block). Times are in the machine's time zone and run only
while it is on. Output of every run: output/agents/<name>/, errors in output/agents/runs.log.
"""
from __future__ import annotations

import re
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# name -> (default schedule, command relative to the vault, what it does, needs)
JOBS = {
    "morning-briefing": ("30 7 * * *", "bash scripts/run-agent.sh morning-briefing",
                         "every morning: open tasks, active projects, yesterday (read-only)", None),
    "nightly-review": ("0 22 * * *", "bash scripts/run-agent.sh nightly-review",
                       "every evening: reviews the day, fixes safe gaps, reports the rest", None),
    "weekly-review": ("0 18 * * 0", "bash scripts/run-command.sh obsidian-review weekly",
                      "Sunday evening: the review note of the week", None),
    "health-check": ("0 9 * * 1", "bash scripts/run-command.sh obsidian-health",
                     "Monday morning: vault health check (duplicates, broken links, stale claims)", None),
    "graph-rebuild": ("15 3 * * *", "bash scripts/graph/run.sh build --full",
                      "every night: full rebuild of the graph index", "scripts/graph/.venv"),
}
CRON_RE = re.compile(r"^(\S+\s+){4}\S+$")


def markers(root: Path) -> tuple[str, str]:
    return f"# >>> second-brain {root} >>>", f"# <<< second-brain {root} <<<"


def available(root: Path = ROOT) -> dict:
    """Jobs whose requirement is installed (graph-rebuild only with the graph layer)."""
    return {n: j for n, j in JOBS.items() if j[3] is None or (root / j[3]).exists()}


def render_block(chosen: dict[str, str], root: Path = ROOT) -> str:
    """chosen: job name -> cron schedule. Lines cd into the vault (quoted: paths may have spaces)."""
    start, end = markers(root)
    lines = [start, "# Managed by scripts/setup.py cron: edit by re-running it, not by hand."]
    for name, when in chosen.items():
        if not CRON_RE.match(when):
            raise ValueError(f"{name}: '{when}' is not a 5-field cron schedule")
        lines.append(f"{when} cd {shlex.quote(str(root))} && {JOBS[name][1]} >/dev/null 2>&1  # {name}")
    lines.append(end)
    return "\n".join(lines) + "\n"


def strip_block(crontab: str, root: Path = ROOT) -> str:
    start, end = markers(root)
    out, inside = [], False
    for line in crontab.splitlines():
        if line == start:
            inside = True
        elif line == end and inside:
            inside = False
        elif not inside:
            out.append(line)
    return "\n".join(out) + ("\n" if out else "")


def installed(crontab: str, root: Path = ROOT) -> dict[str, str]:
    start, end = markers(root)
    found, inside = {}, False
    for line in crontab.splitlines():
        if line in (start, end):
            inside = line == start
        elif inside and "  # " in line and not line.startswith("#"):
            found[line.rsplit("  # ", 1)[1]] = " ".join(line.split()[:5])
    return found


def merge(crontab: str, chosen: dict[str, str], root: Path = ROOT) -> str:
    rest = strip_block(crontab, root)
    return rest + (render_block(chosen, root) if chosen else "")


# --- crontab I/O ------------------------------------------------------------------------------------

def read_crontab() -> str:
    r = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""  # exit 1 = no crontab yet


def write_crontab(text: str) -> None:
    subprocess.run(["crontab", "-"], input=text, text=True, check=True)


def main(args: list[str], root: Path = ROOT) -> int:
    if subprocess.run(["sh", "-c", "command -v crontab"], capture_output=True).returncode != 0:
        print("crontab is not available on this machine: see README, Automation, for the alternatives.")
        return 1
    current = read_crontab()
    if args == ["--show"]:
        jobs = installed(current, root)
        print("\n".join(f"{when}  {name}" for name, when in jobs.items()) or "No jobs installed for this vault.")
        return 0
    if args == ["--remove"]:
        write_crontab(strip_block(current, root))
        print("Jobs of this vault removed from the crontab.")
        return 0
    if args:
        print(__doc__)
        return 1
    print("Before scheduling anything, run each job once by hand (e.g. bash scripts/run-agent.sh "
          "morning-briefing) to check Claude Code works without you.\n")
    already = installed(current, root)
    chosen = {}
    for name, (default, _, what, _) in available(root).items():
        when = already.get(name, default)
        print(f"{name}: {what}")
        while True:
            answer = input(f"  schedule [{when}], 'n' to skip: ").strip()
            if answer.lower() in ("n", "no") or CRON_RE.match(answer or when):
                break
            print("  not a 5-field cron schedule (minute hour day month weekday), e.g. 30 7 * * 1-5")
        if answer.lower() not in ("n", "no"):
            chosen[name] = answer or when
    try:
        new = merge(current, chosen, root)
    except ValueError as e:
        print(f"Nothing changed: {e}")
        return 1
    write_crontab(new)
    print(f"\n{len(chosen)} job(s) installed for this vault." if chosen else "\nNo jobs: block removed.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
