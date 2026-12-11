#!/usr/bin/env python3
"""
vault_health.py - Obsidian Second Brain Health Check

Audits an Obsidian vault for structural issues:
- Duplicate notes (same concept, multiple files)
- Orphaned notes (no incoming links)
- Stale tasks (overdue, no recent activity)
- Notes missing frontmatter
- Notes with frontmatter trapped in a leading ```markdown code fence (unwrap, do not add)
- Empty folders
- Broken internal links
- Templates left in notes (unfilled Templater syntax)
- External claims (amounts, percentages, counts) without a year and a source on the same line

Usage:
    python3 scripts/vault_health.py                # this vault
    python3 scripts/vault_health.py --json         # JSON output (for Claude)
    python3 scripts/vault_health.py --path ~/other-vault
"""

import argparse
import json
import re
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

TODAY = date.today()
EXCLUDE_DIRS = {".obsidian", ".trash", "_trash", ".git", ".claude", "Templates", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache",
                # Non-vault: generated output, mechanical logs, code/tests/docs of the tooling.
                "output", "Logs", "tests", "scripts", "docs", "models"}
FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---", re.DOTALL)
# A note whose entire body was accidentally saved inside a ```markdown code fence:
# the first non-blank line opens a fence and the real frontmatter (---) lives INSIDE it.
# This must be detected separately from genuinely-missing frontmatter, because the naive
# "add frontmatter" fix prepends a SECOND frontmatter block and leaves the body trapped
# in the fence (double corruption). The correct fix is to UNWRAP, not to add.
CODE_FENCE_WRAP_RE = re.compile(r"\A\s*```[^\n]*\n\s*---\s*\n")
# Only split on `|` (display alias) at capture time — `|` never appears inside a
# real note title, so it's unambiguous. `#` is NOT split here: Obsidian resolves
# it the same way we do in check_broken_links — try the full bracket text as a
# literal note title first (a title can legitimately contain "#", e.g. "...
# Claude's #1 Flaw"), and only treat `#...` as a section/block anchor to strip
# if the full text doesn't match any note. Splitting eagerly here would make a
# real "#" in a title indistinguishable from an anchor and produce false
# broken-link positives (see vault_health fix, 2026-09-17).
LINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|[^\]]*)?\]\]")
# Fenced code blocks (e.g. in technical notes) may contain bash
# double-bracket tests like [[ -f "$file" ]] — these match LINK_RE but are not
# wikilinks. Strip fenced code before extracting links so they aren't counted.
CODE_FENCE_RE = re.compile(r"```.*?```", re.DOTALL)
# Inline single-backtick code spans are used deliberately to show a wikilink as
# literal text (e.g. documenting a rejected pattern) without creating a live
# link — strip these too before scanning for real wikilinks.
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
DATE_RE = re.compile(r"due:\s*(\d{4}-\d{2}-\d{2})")
TEMPLATE_RE = re.compile(r"<%.*?%>")
ALIAS_RE = re.compile(r"^aliases:\s*\n((?:\s+-\s+.+\n?)+)", re.MULTILINE)
ALIAS_ITEM_RE = re.compile(r"^\s+-\s+(.+)$", re.MULTILINE)


def parse_aliases(frontmatter: str) -> list:
    """Extract aliases list from frontmatter text."""
    block = ALIAS_RE.search(frontmatter)
    if not block:
        return []
    return [m.strip().strip('"\'').lower() for m in ALIAS_ITEM_RE.findall(block.group(1))]


def load_vault(vault: Path) -> dict:
    notes = {}
    for md in vault.rglob("*.md"):
        parts = md.relative_to(vault).parts
        if any(p in EXCLUDE_DIRS for p in parts):
            continue
        rel = str(md.relative_to(vault))
        content = md.read_text(encoding="utf-8", errors="replace")
        fm_match = FRONTMATTER_RE.match(content)
        frontmatter = fm_match.group(1) if fm_match else ""
        content_for_links = INLINE_CODE_RE.sub("", CODE_FENCE_RE.sub("", content))
        links = [l.strip().rstrip("\\") for l in LINK_RE.findall(content_for_links)]
        due_match = DATE_RE.search(frontmatter)
        notes[rel] = {
            "path": md,
            "rel": rel,
            "stem": md.stem,
            "content": content,
            "frontmatter": frontmatter,
            "has_frontmatter": bool(fm_match),
            "code_fence_wrapped": bool(not fm_match and CODE_FENCE_WRAP_RE.match(content)),
            "links": links,
            "aliases": parse_aliases(frontmatter),
            "due": due_match.group(1) if due_match else None,
            "size": len(content),
        }
    return notes


def check_duplicates(notes: dict) -> list:
    issues = []
    stems = defaultdict(list)
    for rel, note in notes.items():
        norm = re.sub(r"\d{4}-\d{2}-\d{2}", "", note["stem"]).lower()
        norm = re.sub(r"[^a-z0-9 ]", " ", norm).strip()
        norm = re.sub(r"\s+", " ", norm)
        stems[norm].append(rel)
    for norm, files in stems.items():
        if len(files) > 1 and norm.strip():
            issues.append({
                "type": "duplicate",
                "severity": "warning",
                "message": f"Possible duplicates: {norm!r}",
                "files": files,
            })
    return issues


def check_orphans(notes: dict) -> list:
    # Path-qualified links (containing "/") are indexed by their full path text
    # and resolved against the target's actual vault-relative path — never by
    # bare stem — so "[[wiki/boards/Alpha]]" cannot be mistaken for a link to
    # "wiki/projects/Alpha.md" just because both files are named "Alpha.md".
    # Bare links (no "/") keep resolving by exact stem: that ambiguity is real
    # (Obsidian itself would pick one of several same-named notes), but it is
    # at least an EXACT match, never a substring one.
    all_links_by_path = set()
    all_links_bare = set()
    for note in notes.values():
        for link in note["links"]:
            key = link.strip().lower()
            if key.endswith(".md"):
                key = key[:-3]
            if "/" in key:
                all_links_by_path.add(key)
                all_links_by_path.add(key.replace(" ", "-"))
            else:
                all_links_bare.add(key)
                all_links_bare.add(key.replace(" ", "-"))

    def linked_by_path(rel: str) -> bool:
        rel_no_ext = rel[:-3] if rel.lower().endswith(".md") else rel
        rel_lower = rel_no_ext.lower()
        for link_path in all_links_by_path:
            # Exact match, or a suffix on a path-component boundary so
            # Obsidian's shortest-unique-path form (e.g. "[[alpha/README]]"
            # reaching "projects/alpha/README.md") still resolves.
            if rel_lower == link_path or rel_lower.endswith("/" + link_path):
                return True
        return False

    issues = []
    # Leaf/log-like folders that are, by vault design, never expected to
    # receive incoming links (see "Folders" in CLAUDE.md). Matched on
    # the folder that actually decides it: the second path component under
    # "wiki/" (wiki-style layout), or the first component everywhere else
    # (Obsidian-style layout / vault-root folders like wiki/boards/, Logs/).
    skip_folders = {"daily", "logs", "boards", "templates", "reviews", "raw"}

    for rel, note in notes.items():
        parts = rel.split("/")
        if parts[0].lower() == "wiki" and len(parts) > 1:
            folder_key = parts[1].lower()
        else:
            folder_key = parts[0].lower() if "/" in rel else ""
        if folder_key in skip_folders:
            continue
        if rel in ("Welcome.md", "CLAUDE.md", "SOUL.md", "CRITICAL_FACTS.md", "index.md", "README.md"):
            continue
        stem_lower = note["stem"].lower()
        stem_norm = stem_lower.replace("-", " ").replace("_", " ")
        linked = (
            linked_by_path(rel)
            or stem_lower in all_links_bare
            or stem_norm in all_links_bare
            or any(alias in all_links_bare or alias in all_links_by_path for alias in note["aliases"])
        )
        if not linked:
            issues.append({
                "type": "orphan",
                "severity": "info",
                "message": f"No incoming links: {rel}",
                "files": [rel],
            })
    return issues


def check_stale_tasks(notes: dict) -> list:
    issues = []
    for rel, note in notes.items():
        if "task" not in note["frontmatter"].lower() and "kanban" not in note["content"][:200].lower():
            continue
        if note["due"]:
            try:
                due_date = date.fromisoformat(note["due"])
                if due_date < TODAY:
                    days_overdue = (TODAY - due_date).days
                    issues.append({
                        "type": "stale_task",
                        "severity": "warning" if days_overdue > 7 else "info",
                        "message": f"Overdue by {days_overdue}d: {rel}",
                        "files": [rel],
                        "due": note["due"],
                    })
            except ValueError:
                pass
    return issues


def check_missing_frontmatter(notes: dict) -> list:
    issues = []
    # "raw" is excluded because it's immutable historical capture (append-only,
    # enforced by hooks/guard_write.py) - a raw note missing frontmatter is a defect in the ingest
    # pipeline that wrote it, not something this check should ever suggest
    # fixing by editing the file after the fact.
    skip = {"templates", "_trash", ".obsidian", "raw"}
    for rel, note in notes.items():
        parts = [p.lower() for p in rel.split("/")]
        if any(s in parts for s in skip):
            continue
        if rel in ("Welcome.md", "CLAUDE.md", "SOUL.md", "CRITICAL_FACTS.md", "index.md", "README.md"):
            continue
        if note.get("code_fence_wrapped"):
            # Reported by check_code_fence_wrapped instead. The frontmatter exists but is
            # trapped in a code fence - adding a new block here would duplicate it.
            continue
        if not note["has_frontmatter"] and note["size"] > 50:
            issues.append({
                "type": "no_frontmatter",
                "severity": "warning",
                "message": f"Missing frontmatter: {rel}",
                "files": [rel],
            })
    return issues


def check_code_fence_wrapped(notes: dict) -> list:
    """Notes whose frontmatter + body were accidentally saved inside a leading ```markdown
    code fence. Flagged separately (and as an error) because the fix is to UNWRAP the fence,
    NOT to add frontmatter - the naive add-frontmatter fix produces duplicate frontmatter."""
    issues = []
    skip = {"templates", "_trash", ".obsidian"}
    for rel, note in notes.items():
        parts = [p.lower() for p in rel.split("/")]
        if any(s in parts for s in skip):
            continue
        if note.get("code_fence_wrapped"):
            issues.append({
                "type": "code_fence_wrapped",
                "severity": "error",
                "message": f"Frontmatter trapped in a code fence - unwrap, don't add: {rel}",
                "files": [rel],
            })
    return issues


def check_empty_folders(vault: Path) -> list:
    issues = []
    for folder in vault.rglob("*/"):
        if any(p in EXCLUDE_DIRS for p in folder.parts):
            continue
        if not folder.is_dir():
            continue
        if not list(folder.iterdir()):
            rel = str(folder.relative_to(vault))
            issues.append({
                "type": "empty_folder",
                "severity": "info",
                "message": f"Empty folder: {rel}/",
                "files": [],
            })
    return issues


_EM_DASH, _EN_DASH = "\u2014", "\u2013"


def _normalize_dashes(s: str) -> str:
    """Convert em-dash (U+2014) and en-dash (U+2013) to a regular hyphen.

    Vault naming conventions often use em-dashes in filenames (e.g.
    `2026-05-22 - Learnings Review.md`). Wikilinks that reference the same
    note with a regular hyphen (`[[2026-05-22 - Learnings Review]]`) should
    still resolve. Normalize both sides before comparison.
    """
    return s.replace(_EM_DASH, "-").replace(_EN_DASH, "-")


def check_broken_links(notes: dict, vault: Path) -> list:
    all_stems = {note["stem"].lower(): rel for rel, note in notes.items()}
    # also index stems with em-dashes normalized to regular hyphens so a
    # wikilink written with `-` still matches a filename written with `-`
    all_stems_dash_norm = {
        _normalize_dashes(note["stem"]).lower(): rel for rel, note in notes.items()
    }
    # build alias → rel lookup so [[Full Name]] resolves if the note has that alias
    all_aliases: dict[str, str] = {}
    for rel, note in notes.items():
        for alias in note["aliases"]:
            all_aliases[alias.lower()] = rel

    # Operating manuals contain example wikilinks like [[wikilinks]], [[Related Project]],
    # [[Links]] as syntax demonstrations, not as real references. Skip them from the
    # broken-link scan so they don't generate dozens of false positives per scan.
    SKIP_FROM_LINK_SCAN = {"CLAUDE.md", "README.md"}
    # Whole directories of tool/prompt documentation that routinely use
    # `[[example]]` wikilink syntax to illustrate the convention, not to
    # reference real notes.
    # raw/ is immutable historical capture (messages, ingested sources,
    # verbatim quotes), append-only by hooks/guard_write.py - it can
    # quote a wikilink that was broken (or has since been fixed/removed) at the
    # time of capture. That's a snapshot
    # of the past, not a live reference, and must never be "fixed" by editing raw/.
    SKIP_DIRS_FROM_LINK_SCAN = {
        ".claude/skills", ".claude/agents",
        "raw",
    }

    issues = []
    for rel, note in notes.items():
        if Path(rel).name in SKIP_FROM_LINK_SCAN:
            continue
        if any(rel.startswith(d + "/") for d in SKIP_DIRS_FROM_LINK_SCAN):
            continue
        for link in note["links"]:

            def try_resolve(candidate_link: str) -> bool:
                # Take the last path segment. Try it UNSTRIPPED first — the indexed
                # "stem" is `Path.stem`, which only removes the FINAL ".md" extension,
                # so a note literally titled "... on CLAUDE.md" has stem "... on
                # CLAUDE.md" (the trailing ".md" is part of the title, not stripped).
                # Only fall back to stripping a trailing ".md" from the link text for
                # the separate case of a wikilink that mistakenly included the real
                # file extension (e.g. "[[Some Note.md]]" -> stem "Some Note").
                link_base = candidate_link.rsplit("/", 1)[-1]
                link_base_candidates = [link_base]
                if link_base.lower().endswith(".md"):
                    link_base_candidates.append(link_base[:-3])

                for candidate in link_base_candidates:
                    link_stem = candidate.lower()
                    link_norm = link_stem.replace("-", " ").replace("_", " ")
                    link_dash_norm = _normalize_dashes(link_stem)
                    if (
                        link_stem in all_stems
                        or link_norm in all_stems
                        or link_stem in all_aliases
                        or link_norm in all_aliases
                        or link_dash_norm in all_stems_dash_norm
                    ):
                        return True

                # Fall back to checking the real filesystem for the link as a
                # literal relative path. This covers two cases the note index
                # can't see: (1) links into directories excluded from indexing
                # (e.g. .claude/skills, .claude/agents - real files that are
                # deliberately not "vault notes"), and (2) links to non-.md
                # attachments (images, PDFs, etc.) that check_broken_links was
                # never taught to index because load_vault only walks *.md.
                target = vault / candidate_link
                if target.is_dir() or target.is_file():
                    return True
                if not target.suffix:
                    # No extension in the link text (the common wikilink case) -
                    # try it as a note path outside the index (e.g. an excluded dir).
                    return (vault / f"{candidate_link}.md").is_file()
                return False

            # Try the literal bracket text first — a note title can legitimately
            # contain "#" (see LINK_RE comment). Only if that fails do we treat a
            # "#" in the link as an Obsidian section/block anchor and retry with
            # it stripped — this is exactly the order Obsidian itself resolves
            # `[[X#Y]]` links in.
            resolved = try_resolve(link)
            if not resolved and "#" in link:
                resolved = try_resolve(link.split("#", 1)[0].strip())

            if not resolved:
                issues.append({
                    "type": "broken_link",
                    "severity": "warning",
                    "message": f"Broken link [[{link}]] in {rel}",
                    "files": [rel],
                })
    return issues


def check_template_leftovers(notes: dict) -> list:
    issues = []
    for rel, note in notes.items():
        # Skip files in any templates folder regardless of case.
        # Vault conventions vary: Templates/, templates/, etc.
        parts = rel.split("/")
        if any(p.lower() == "templates" for p in parts):
            continue
        if TEMPLATE_RE.search(note["content"]):
            issues.append({
                "type": "template_leftover",
                "severity": "error",
                "message": f"Unfilled template syntax in: {rel}",
                "files": [rel],
            })
    return issues


# External claims (CLAUDE.md, "AI-first rules for every note", rule 4): a line with figures "from outside"
# (amounts, percentages, stars, users, millions) must carry on the same line a year and a source
# (URL or wikilink to raw/ or Research/, or the note's single source in `sources:`). Heuristic: reports, never blocks.
# Units are matched in English and Italian; add your vault language's words if needed.
CLAIM_FOLDERS = ("wiki/entities/", "wiki/concepts/", "Research/")
CLAIM_RE = re.compile(r"(?:[$€]|\b(?:CHF|USD|EUR)\b)\s?\d|\d[\d.,']*\s?(?:%|\b(?:stelle|stars|utenti|users|milioni|miliardi|million|billion)\b)")
CLAIM_DATE_RE = re.compile(r"\b20\d\d\b")  # the year is enough: "(as of 2026-04)" and "July 2026" are both anchored
CLAIM_SOURCE_RE = re.compile(r"https?://|\[\[(?:raw|Research)/")
SOURCES_RE = re.compile(r"(?ms)^sources:(.*?)(?=^\S|\Z)")


def check_unsourced_claims(notes: dict) -> list:
    issues = []
    for rel, note in notes.items():
        if not rel.startswith(CLAIM_FOLDERS):
            continue
        body = CODE_FENCE_RE.sub("", note["content"][FRONTMATTER_RE.match(note["content"]).end():]
                                 if note["has_frontmatter"] else note["content"])
        # a note with a single source in the frontmatter (e.g. one video) need not repeat it on every line
        single_source = len(re.findall(r"https?://|\[\[", SOURCES_RE.search(note["frontmatter"]).group(1))) == 1 \
            if SOURCES_RE.search(note["frontmatter"]) else False
        bad = [l.strip() for l in body.splitlines()
               if not l.lstrip().startswith(("#", "|")) and CLAIM_RE.search(l)
               and not (CLAIM_DATE_RE.search(l) and (single_source or CLAIM_SOURCE_RE.search(l)))]
        if bad:
            example = bad[0] if len(bad[0]) <= 120 else bad[0][:119] + "…"
            issues.append({
                "type": "unsourced_claim",
                "severity": "info",
                "message": f"{len(bad)} lines with figures but no year or source in {rel}, e.g.: {example}",
                "files": [rel],
            })
    return issues


def run_health_check(vault: Path) -> dict:
    # Progress goes to stderr so `--json` stdout is clean and machine-parseable.
    print(f"🔍 Scanning vault: {vault}\n", file=sys.stderr)
    notes = load_vault(vault)
    print(f"   Found {len(notes)} notes\n", file=sys.stderr)

    checks = [
        ("Duplicates", check_duplicates(notes)),
        ("Orphans", check_orphans(notes)),
        ("Stale tasks", check_stale_tasks(notes)),
        ("Code-fence-wrapped notes", check_code_fence_wrapped(notes)),
        ("Missing frontmatter", check_missing_frontmatter(notes)),
        ("Empty folders", check_empty_folders(vault)),
        ("Broken links", check_broken_links(notes, vault)),
        ("Template leftovers", check_template_leftovers(notes)),
        ("Unsourced claims", check_unsourced_claims(notes)),
    ]

    all_issues = []
    counts = {}
    for label, issues in checks:
        counts[label] = len(issues)
        all_issues.extend(issues)

    return {
        "vault": str(vault),
        "scanned": TODAY.isoformat(),
        "total_notes": len(notes),
        "total_issues": len(all_issues),
        "counts": counts,
        "issues": all_issues,
    }


def print_report(result: dict):
    print("=" * 60)
    print(f"  VAULT HEALTH REPORT - {result['scanned']}")
    print("=" * 60)
    print(f"  Notes scanned: {result['total_notes']}")
    print(f"  Issues found:  {result['total_issues']}")
    print()

    if result["total_issues"] == 0:
        print("✅ Vault is clean. No issues found.")
        return

    severity_icon = {"error": "🔴", "warning": "🟡", "info": "⚪"}

    for label, count in result["counts"].items():
        if count > 0:
            print(f"  {label}: {count}")

    print()
    by_type = defaultdict(list)
    for issue in result["issues"]:
        by_type[issue["type"]].append(issue)

    for issue_type, issues in by_type.items():
        icon = severity_icon.get(issues[0]["severity"], "⚪")
        print(f"\n{icon} {issue_type.replace('_', ' ').title()} ({len(issues)})")
        print("-" * 50)
        for issue in issues[:10]:
            print(f"  {issue['message']}")
        if len(issues) > 10:
            print(f"  ... and {len(issues) - 10} more")

    print()
    print("=" * 60)
    print("Tip: run with --json for machine-readable output to pipe into Claude.")


def main():
    parser = argparse.ArgumentParser(description="Obsidian vault health checker")
    parser.add_argument("--path", default=str(Path(__file__).resolve().parent.parent), help="Path to the vault (default: this vault)")
    parser.add_argument("--json", action="store_true", help="Output as JSON (for Claude)")
    args = parser.parse_args()

    vault = Path(args.path).expanduser().resolve()
    if not vault.exists():
        print(f"❌ Vault not found: {vault}")
        return 1

    result = run_health_check(vault)

    if args.json:
        print(json.dumps(result, indent=2, default=str))
    else:
        print_report(result)


if __name__ == "__main__":
    main()
