"""Turn the /onboarding interview into the files that tell Claude who the owner is.

The interview (skill `.claude/skills/onboarding`) only collects answers into a JSON file; this
script decides the structure, so every vault gets the same shape whatever the conversation was:

- SOUL.md                    identity file: who the owner is, how they think, how to talk to them
- CRITICAL_FACTS.md          the few facts loaded in every session (imported by CLAUDE.md)
- wiki/people/<Name>.md      the owner as a person note (model person)
- wiki/projects/<P>.md + wiki/boards/<P>.md   one per project mentioned (model project + board)

Every generated note is validated against its model on a scratch copy of the vault before
anything is written: either all files pass, or nothing is written.

Usage:
  onboarding.py example                      print an example answers file
  onboarding.py apply <answers.json> [--dry-run] [--force]
      --force rewrites SOUL.md and CRITICAL_FACTS.md if they exist (re-onboarding);
      existing person/project notes are never overwritten, only reported.
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import new_note  # noqa: E402
import validate_vault  # noqa: E402
from note_lib import ROOT, load_schemas  # noqa: E402

EXAMPLE = {
    "name": "Jane Doe",
    "preferred_name": "Jane",
    "pronouns": "she/her",
    "location": "Turin, Italy",
    "timezone": "Europe/Rome",
    "languages": {"vault": "English", "chat": "English"},
    "work": {"role": "Product designer", "organization": "Acme", "description": "Designs onboarding flows for a B2B app."},
    "focus": "Shipping the new onboarding and learning to cook",
    "projects": [{"name": "Acme Onboarding Redesign", "status": "active", "area": "work",
                  "summary": "Redesign of the first-run experience of the Acme app, due in Q1."}],
    "personality": ["Curious, likes to understand why before how"],
    "communication_style": ["Short answers first, details on request"],
    "values": ["Honesty over comfort"],
    "interests": ["Cooking", "Bouldering"],
    "tools": ["MacBook, Obsidian, Figma"],
    "life_context": ["Lives with a partner and a cat"],
    "goals": ["Lead a design team within two years"],
    "assistant": {"name": "Second Brain", "persona": "A thinking partner with memory, not a generic assistant",
                  "do": ["Start from what the vault already knows", "Disagree when I am wrong"],
                  "dont": ["No preambles or flattery"]},
    "how_to_interact": ["Ask at most one clarifying question", "Point out contradictions with past decisions"],
}

LIST_SECTIONS = [  # (answers key, SOUL.md heading)
    ("personality", "Personality"),
    ("communication_style", "Communication style"),
    ("values", "Values"),
    ("interests", "Interests"),
    ("tools", "Tools and setup"),
    ("life_context", "Life context"),
    ("goals", "Goals"),
]
EMPTY = "<!-- not shared yet: fill in as the second brain learns it -->"
INVALID_CHARS = new_note.INVALID_CHARS


# --- Answers ------------------------------------------------------------------

def _strings(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError(f"expected a list of strings, got {value!r}")
    return [v.strip() for v in value if v.strip()]


def check_answers(a: dict) -> dict:
    """Normalized answers; ValueError with every problem found."""
    errors = []
    if not isinstance(a, dict):
        raise ValueError("the answers file must be a JSON object")
    name = str(a.get("name") or "").strip()
    if not name:
        errors.append("name is required")
    elif INVALID_CHARS.search(name):
        errors.append(f"name {name!r} contains characters not allowed in a file name")
    out = {"name": name, "preferred_name": str(a.get("preferred_name") or name.split(" ")[0]).strip()}
    for key in ("pronouns", "location", "timezone", "focus"):
        out[key] = str(a.get(key) or "").strip()
    langs = a.get("languages") or {}
    out["languages"] = {"vault": str(langs.get("vault") or "English").strip(),
                        "chat": str(langs.get("chat") or langs.get("vault") or "English").strip()}
    work = a.get("work") or {}
    out["work"] = {k: str(work.get(k) or "").strip() for k in ("role", "organization", "description")}
    for key, _ in LIST_SECTIONS + [("how_to_interact", "")]:
        try:
            out[key] = _strings(a.get(key))
        except ValueError as e:
            errors.append(f"{key}: {e}")
    assistant = a.get("assistant") or {}
    out["assistant"] = {"name": str(assistant.get("name") or "Second Brain").strip(),
                        "persona": str(assistant.get("persona") or "").strip()}
    for key in ("do", "dont"):
        try:
            out["assistant"][key] = _strings(assistant.get(key))
        except ValueError as e:
            errors.append(f"assistant.{key}: {e}")
    allowed = load_schemas()["project"]["fields"]["status"]["enum"]
    out["projects"] = []
    for i, p in enumerate(a.get("projects") or []):
        pname = str((p or {}).get("name") or "").strip()
        status = str(p.get("status") or "active").strip()
        if not pname or INVALID_CHARS.search(pname):
            errors.append(f"projects[{i}]: invalid name {pname!r}")
        if status not in allowed:
            errors.append(f"projects[{i}]: status {status!r} not allowed ({', '.join(allowed)})")
        out["projects"].append({"name": pname, "status": status, "area": str(p.get("area") or "").strip(),
                                "summary": str(p.get("summary") or "").strip()})
    if errors:
        raise ValueError("; ".join(errors))
    return out


def person_title(a: dict) -> str:
    """The owner's note name: 'First Last', or 'First (owner)' when only one word is known."""
    return a["name"] if re.fullmatch(r"\S+ \S.*", a["name"]) else f"{a['name']} (owner)"


# --- Rendering ----------------------------------------------------------------

def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {i}" for i in items) if items else EMPTY


def _project_link(p: dict) -> str:
    return f"[[wiki/projects/{p['name']}|{p['name']}]]"


def render_soul(a: dict, day: datetime.date) -> str:
    who = a["preferred_name"]
    pron = a["pronouns"] or "they/them (not stated: use they/them)"
    identity = [f"**Name:** {a['name']} (goes by {who})", f"**Pronouns:** {pron}"]
    if a["location"]:
        identity.append(f"**Location:** {a['location']}")
    if a["timezone"]:
        identity.append(f"**Timezone:** {a['timezone']}")
    identity.append(f"**Languages:** vault notes in {a['languages']['vault']}, chat in {a['languages']['chat']}")
    work = [f"**{k.capitalize()}:** {v}" for k, v in a["work"].items() if v]
    projects = [f"{_project_link(p)} ({p['status']})" + (f": {p['summary']}" if p["summary"] else "") for p in a["projects"]]
    focus = ([f"{a['focus']} (as of {day.isoformat()})"] if a["focus"] else []) + projects
    assistant = a["assistant"]
    behave = [f"**Name:** {assistant['name']}. Present yourself as {assistant['name']}, the second brain of {who}, "
              "not as a generic AI assistant."]
    if assistant["persona"]:
        behave.append(f"**Persona:** {assistant['persona']}")
    behave += [f"**Do:** {d}" for d in assistant["do"]] + [f"**Don't:** {d}" for d in assistant["dont"]]

    parts = [
        "---", f"date: {day.isoformat()}", "type: identity", "tags: [identity, meta]", "ai-first: true", "---", "",
        "## For future Claude", "",
        f"Identity file of {a['name']}, the owner of this vault. Read it to understand who {who} is, how they think "
        f"and how to talk to them: it shapes every interaction. Generated by /onboarding on {day.isoformat()}; "
        "update it (with dates) whenever you learn something durable.", "",
        "## Identity", "", _bullets(identity), "",
        "## Work", "", _bullets(work), "",
        "## Current focus", "", _bullets(focus), "",
    ]
    for key, heading in LIST_SECTIONS:
        parts += [f"## {heading}", "", _bullets(a[key]), ""]
    parts += ["## How the second brain behaves", "", _bullets(behave), "",
              f"## How to interact with {who}", "", _bullets(a["how_to_interact"]), ""]
    return "\n".join(parts)


def render_critical_facts(a: dict, day: datetime.date, person: str) -> str:
    d = day.isoformat()
    facts = [f"**Name:** {a['name']} (goes by {a['preferred_name']}"
             + (f", {a['pronouns']}" if a["pronouns"] else "") + f") — full profile in [[SOUL]] and [[wiki/people/{person}]]",
             f"**Languages:** vault notes in {a['languages']['vault']}; chat in {a['languages']['chat']}; "
             "code, tool names and quotes in their original language",
             f"**Second brain name:** {a['assistant']['name']}"]
    if a["timezone"] or a["location"]:
        facts.append(f"**Timezone / location:** {' — '.join(v for v in (a['timezone'], a['location']) if v)}")
    role = " @ ".join(v for v in (a["work"]["role"], a["work"]["organization"]) if v)
    if role:
        facts.append(f"**Role (as of {d}):** {role}")
    if a["projects"]:
        facts.append(f"**Projects (as of {d}):** " + ", ".join(f"{_project_link(p)} ({p['status']})" for p in a["projects"]))
    if a["focus"]:
        facts.append(f"**Current focus (as of {d}):** {a['focus']}")
    if a["communication_style"]:
        facts.append(f"**Style:** {'; '.join(a['communication_style'])}")
    return "# Critical Facts\n\n" + "\n".join(f"- {f}" for f in facts) + "\n"


def _scalar(value: str) -> str:
    return json.dumps(value) if any(c in value for c in ':#[]{},&*!|>\'"%@`') else value


def _fill(template: str, preamble: str, fields: dict[str, str]) -> str:
    """Template with the preamble placeholder replaced and `fields` set (replaced or appended) in the frontmatter.

    Values are YAML already: pass lists as "[a, b]", strings through _scalar().
    """
    text = re.sub(r"<!-- 2-3 self-contained sentences.*?-->", lambda _: preamble, template, count=1, flags=re.S)
    head, sep, body = text.partition("\n---\n")
    for key, value in fields.items():
        line = f"{key}: {value}"
        if re.search(rf"(?m)^{re.escape(key)}:.*$", head):
            head = re.sub(rf"(?m)^{re.escape(key)}:.*$", lambda _: line, head, count=1)
        else:
            head += "\n" + line
    return head + sep + body


def render_notes(a: dict, day: datetime.date, root: Path) -> list[tuple[str, str]]:
    """[(rel path, content)] of the notes to create, skipping those that already exist."""
    out = []
    rel = f"wiki/people/{person_title(a)}.md"
    if not (root / rel).exists():
        fields = {"relationship": _scalar("self (vault owner)")}
        if a["preferred_name"] != a["name"]:
            fields["aliases"] = "[" + _scalar(a["preferred_name"]) + "]"
        for key, src in (("role", a["work"]["role"]), ("company", a["work"]["organization"]), ("location", a["location"])):
            if src:
                fields[key] = _scalar(src)
        text = _fill(new_note.render("person", root, day),
                     f"{a['name']} is the owner of this vault. Identity, tone and preferences are in [[SOUL]]; "
                     "this note holds the facts about them as a person, like any other person note.", fields)
        if a["work"]["description"]:
            text = text.replace("## Profile\n", f"## Profile\n\n{a['work']['description']}\n", 1)
        out.append((rel, text))
    for p in a["projects"]:
        prel = f"wiki/projects/{p['name']}.md"
        if (root / prel).exists():
            continue
        summary = p["summary"] or f"A project of {a['preferred_name']}."
        fields = {"status": p["status"]}
        if p["area"]:
            fields["area"] = _scalar(p["area"])
        out.append((prel, _fill(new_note.render("project", root, day),
                                f"{summary} Recorded during onboarding on {day.isoformat()}.", fields)))
        brel = f"wiki/boards/{p['name']}.md"
        if not (root / brel).exists():
            out.append((brel, _fill(new_note.render("board", root, day),
                                    f"Kanban board of the project [[wiki/projects/{p['name']}|{p['name']}]]: "
                                    "every task of that project, by column.", {})))
    return out


# --- Apply --------------------------------------------------------------------

def plan(answers: dict, root: Path = ROOT, day: datetime.date | None = None, force: bool = False) -> tuple[list[tuple[str, str]], list[str]]:
    """([(rel path, content)] to write, [notes skipped because they exist]). ValueError if it cannot proceed."""
    day = day or datetime.date.today()
    a = check_answers(answers)
    if (root / "SOUL.md").exists() and not force:
        raise ValueError("SOUL.md already exists: the vault is onboarded (use --force to regenerate SOUL.md and CRITICAL_FACTS.md)")
    notes = render_notes(a, day, root)
    wanted = [f"wiki/people/{person_title(a)}.md"] + [f"wiki/projects/{p['name']}.md" for p in a["projects"]]
    skipped = [w for w in wanted if (root / w).exists()]
    files = [("SOUL.md", render_soul(a, day)), ("CRITICAL_FACTS.md", render_critical_facts(a, day, person_title(a)))] + notes

    # all-or-nothing: validate the notes on a scratch copy before touching the vault
    with tempfile.TemporaryDirectory() as tmp:
        snap = Path(tmp)
        shutil.copytree(root / "models", snap / "models", ignore=shutil.ignore_patterns("__pycache__"))
        for rel, content in notes:
            (snap / rel).parent.mkdir(parents=True, exist_ok=True)
            (snap / rel).write_text(content, encoding="utf-8")
        problems = validate_vault.validate_paths([rel for rel, _ in notes], snap)
    if problems:
        raise ValueError("generated notes do not pass their models:\n" + "\n".join(f"- {p}" for p in problems))
    return files, skipped


TEMPLATE_MARKER = ".template-repo"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("example")
    ap = sub.add_parser("apply")
    ap.add_argument("answers")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)

    if args.cmd == "example":
        print(json.dumps(EXAMPLE, indent=2, ensure_ascii=False))
        return 0
    try:
        answers = json.loads(Path(args.answers).read_text(encoding="utf-8"))
        files, skipped = plan(answers, force=args.force)
    except (OSError, ValueError) as e:
        print(f"onboarding: {e}", file=sys.stderr)
        return 1
    for rel, content in files:
        if args.dry_run:
            print(f"===== {rel}\n{content}")
            continue
        (ROOT / rel).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / rel).write_text(content, encoding="utf-8")
        print(f"wrote {rel}")
    for rel in skipped:
        print(f"kept {rel} (already exists)")
    marker = ROOT / TEMPLATE_MARKER
    if not args.dry_run and marker.exists():
        marker.unlink()  # this is now someone's vault: the template's no-personal-data check is off
        print(f"removed {TEMPLATE_MARKER} (template marker)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
