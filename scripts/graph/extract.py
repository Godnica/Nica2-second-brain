"""Deterministic extraction of the markdown vault into Node/Edge. No LLM."""
from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
import hashlib
import re
import yaml

from . import config


@dataclass
class Node:
    id: str
    type: str
    title: str
    fm: dict
    body: str
    content_hash: str


@dataclass
class Edge:
    src: str
    dst: str
    rel_type: str
    source_field: str
    context: str = ""


_FM_RE = re.compile(r"^---\n(.*?)\n---\n?(.*)$", re.DOTALL)


def parse_frontmatter(text: str) -> tuple[dict, str]:
    m = _FM_RE.match(text)
    if not m:
        return {}, text
    try:
        fm = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError:
        fm = {}
    if not isinstance(fm, dict):
        fm = {}
    return fm, m.group(2)


def _title(body: str, path: Path) -> str:
    for line in body.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return path.stem


def parse_note(path: Path, vault_root: Path) -> Node:
    raw = path.read_bytes()
    text = raw.decode("utf-8", errors="replace")
    fm, body = parse_frontmatter(text)
    rel = path.relative_to(vault_root).as_posix()
    node_type = fm.get("type") or path.parent.name
    return Node(
        id=rel,
        type=str(node_type),
        title=_title(body, path),
        fm=fm,
        body=body,
        content_hash=hashlib.sha256(raw).hexdigest(),
    )


_LINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|[^\]]+)?\]\]")

_REL_FIELD_MAP = {
    "related-people": "RELATED_PERSON",
    "related-projects": "RELATED_PROJECT",
}


def wikilinks(text: str) -> list[tuple[str, str]]:
    out = []
    for line in text.splitlines():
        for m in _LINK_RE.finditer(line):
            out.append((m.group(1).strip(), line.strip()))
    return out


def resolve(target: str, id_index: dict[str, str]) -> str | None:
    key = target.strip().lower()
    if key in id_index:
        return id_index[key]
    # try as a path with the .md extension
    if key.endswith(".md") and key[:-3] in id_index:
        return id_index[key[:-3]]
    # try by stem (last path segment)
    stem = key.rsplit("/", 1)[-1]
    return id_index.get(stem)


def edges_from_note(node: Node, id_index: dict[str, str]) -> list[Edge]:
    edges: list[Edge] = []
    # 1) typed relations from the frontmatter
    for field_name, rel_type in _REL_FIELD_MAP.items():
        raw_list = node.fm.get(field_name) or []
        if isinstance(raw_list, str):
            raw_list = [raw_list]
        for raw in raw_list:
            for target, _ctx in wikilinks(str(raw)) or [(str(raw), "")]:
                dst = resolve(target, id_index)
                if dst is None:
                    edges.append(Edge(node.id, target, f"{rel_type}_DANGLING",
                                      f"frontmatter:{field_name}"))
                elif dst != node.id:
                    edges.append(Edge(node.id, dst, rel_type,
                                      f"frontmatter:{field_name}"))
    # 2) mentions in the body
    for target, ctx in wikilinks(node.body):
        dst = resolve(target, id_index)
        if dst is None:
            edges.append(Edge(node.id, target, "MENTIONS_DANGLING", "body", ctx))
        elif dst != node.id:
            edges.append(Edge(node.id, dst, "MENTIONS", "body", ctx))
    return edges


_TASK_RE = re.compile(r"^\s*- \[( |x|X)\]\s+(.*)$")
_DUE_RE = re.compile(r"(?:📅|due:|@\{)\s*(\d{4}-\d{2}-\d{2})")  # @{date} is the Obsidian Kanban form


def parse_board(path: Path, vault_root: Path, id_index: dict[str, str]) -> tuple[list[Node], list[Edge]]:
    rel = path.relative_to(vault_root).as_posix()
    project_id = resolve(path.stem, id_index)  # board filename == project name
    text = path.read_text(encoding="utf-8", errors="replace")
    nodes: list[Node] = []
    edges: list[Edge] = []
    n = 0
    for line in text.splitlines():
        m = _TASK_RE.match(line)
        if not m:
            continue
        n += 1
        done = m.group(1).lower() == "x"
        title = m.group(2).strip()
        due_m = _DUE_RE.search(title)
        due = due_m.group(1) if due_m else None
        tid = f"{rel}#t{n}"
        nodes.append(Node(id=tid, type="task", title=title,
                          fm={"done": done, "due": due, "board": rel},
                          body=title,
                          content_hash=hashlib.sha256(line.encode("utf-8")).hexdigest()))
        if project_id:
            edges.append(Edge(tid, project_id, "IN_PROJECT", "board"))
    return nodes, edges


def build_index(paths: list[Path], vault_root: Path) -> dict[str, str]:
    idx: dict[str, str] = {}
    for p in paths:
        rel = p.relative_to(vault_root).as_posix()
        idx[rel.lower()] = rel
        idx[rel[:-3].lower()] = rel                 # without .md
        idx[p.stem.lower()] = rel                   # bare stem
    return idx


def _iter_paths(vault_root: Path) -> list[Path]:
    seen: set[Path] = set()
    for glob in config.INDEX_GLOBS:
        for p in vault_root.glob(glob):
            if p.is_file():
                seen.add(p)
    return sorted(seen)


def extract(vault_root: Path) -> tuple[list[Node], list[Edge]]:
    paths = _iter_paths(vault_root)
    id_index = build_index(paths, vault_root)
    nodes: list[Node] = []
    edges: list[Edge] = []
    for p in paths:
        rel = p.relative_to(vault_root).as_posix()
        if rel.startswith("wiki/boards/"):
            b_nodes, b_edges = parse_board(p, vault_root, id_index)
            nodes.extend(b_nodes)
            edges.extend(b_edges)
        else:
            node = parse_note(p, vault_root)
            nodes.append(node)
            edges.extend(edges_from_note(node, id_index))
    return nodes, edges
