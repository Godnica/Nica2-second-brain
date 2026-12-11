from pathlib import Path
import textwrap
from graph.extract import parse_frontmatter, parse_note, wikilinks, resolve, edges_from_note, Node


def _write(tmp_path, rel, content):
    p = tmp_path / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(textwrap.dedent(content), encoding="utf-8")
    return p


def test_parse_frontmatter_splits_yaml_and_body():
    fm, body = parse_frontmatter("---\ntype: person\ntags: [a, b]\n---\n\nHello body\n")
    assert fm["type"] == "person"
    assert fm["tags"] == ["a", "b"]
    assert body.strip() == "Hello body"


def test_parse_frontmatter_no_frontmatter():
    fm, body = parse_frontmatter("Just text, no frontmatter")
    assert fm == {}
    assert body.strip() == "Just text, no frontmatter"


def test_parse_note_builds_node(tmp_path):
    _write(tmp_path, "wiki/people/Marco.md",
           "---\ntype: person\ntags: [person]\n---\n\n# Marco\n\nMarco is Alice's brother.\n")
    node = parse_note(tmp_path / "wiki/people/Marco.md", tmp_path)
    assert node.id == "wiki/people/Marco.md"
    assert node.type == "person"
    assert node.title == "Marco"
    assert "brother" in node.body
    assert len(node.content_hash) == 64  # sha256 hex


def test_parse_note_type_falls_back_to_folder(tmp_path):
    _write(tmp_path, "wiki/decisions/D1.md", "---\ntags: [x]\n---\n\n# D1\n")
    node = parse_note(tmp_path / "wiki/decisions/D1.md", tmp_path)
    assert node.type == "decisions"  # folder fallback when no `type:` field


def test_wikilinks_extracts_targets_with_context():
    links = wikilinks("See [[wiki/people/Alice]] and [[Mattia]] here.")
    targets = [t for t, _ in links]
    assert "wiki/people/Alice" in targets
    assert "Mattia" in targets
    assert "See" in links[0][1]


def test_resolve_by_full_path_and_by_stem():
    idx = {"wiki/people/alice": "wiki/people/Alice.md",
           "alice": "wiki/people/Alice.md"}
    assert resolve("wiki/people/Alice", idx) == "wiki/people/Alice.md"
    assert resolve("Alice", idx) == "wiki/people/Alice.md"
    assert resolve("Nonexistent", idx) is None


def test_edges_from_frontmatter_relations():
    node = Node(id="wiki/people/Marco.md", type="person", title="Marco",
                fm={"related-people": ["[[wiki/people/Alice]]"],
                    "related-projects": ["[[wiki/projects/Atlas]]"]},
                body="", content_hash="x")
    idx = {"wiki/people/alice": "wiki/people/Alice.md",
           "wiki/projects/atlas": "wiki/projects/Atlas.md"}
    edges = edges_from_note(node, idx)
    rels = {(e.dst, e.rel_type) for e in edges}
    assert ("wiki/people/Alice.md", "RELATED_PERSON") in rels
    assert ("wiki/projects/Atlas.md", "RELATED_PROJECT") in rels


def test_edges_from_body_mentions_and_dangling():
    node = Node(id="wiki/entities/E.md", type="entity", title="E",
                fm={}, body="Linked to [[wiki/people/Alice]] and [[Ghost]].",
                content_hash="x")
    idx = {"wiki/people/alice": "wiki/people/Alice.md"}
    edges = edges_from_note(node, idx)
    mentions = {(e.dst, e.rel_type) for e in edges}
    assert ("wiki/people/Alice.md", "MENTIONS") in mentions
    assert ("Ghost", "MENTIONS_DANGLING") in mentions  # unresolved kept for gap-finding


def test_edges_from_unresolved_frontmatter_relation_is_dangling():
    node = Node(id="wiki/people/Marco.md", type="person", title="Marco",
                fm={"related-people": ["[[wiki/people/Ghost]]"]},  # not in index
                body="", content_hash="x")
    edges = edges_from_note(node, {})  # empty index → unresolved
    assert ("wiki/people/Ghost", "RELATED_PERSON_DANGLING") in {(e.dst, e.rel_type) for e in edges}


def test_edges_from_scalar_frontmatter_relation():
    node = Node(id="wiki/people/Marco.md", type="person", title="Marco",
                fm={"related-people": "[[wiki/people/Alice]]"},  # scalar, not a list
                body="", content_hash="x")
    idx = {"wiki/people/alice": "wiki/people/Alice.md"}
    edges = edges_from_note(node, idx)
    assert ("wiki/people/Alice.md", "RELATED_PERSON") in {(e.dst, e.rel_type) for e in edges}


from graph.extract import parse_board


def test_parse_board_makes_task_nodes_and_in_project_edges(tmp_path):
    _write(tmp_path, "wiki/projects/Atlas.md", "---\ntype: project\n---\n# Atlas\n")
    _write(tmp_path, "wiki/boards/Atlas.md", """
        ---
        type: board
        ---
        ## Backlog
        - [ ] Rinnova dominio 📅 2026-07-20
        - [x] Task already done
        """)
    idx = {"wiki/projects/atlas": "wiki/projects/Atlas.md",
           "atlas": "wiki/projects/Atlas.md"}
    nodes, edges = parse_board(tmp_path / "wiki/boards/Atlas.md", tmp_path, idx)
    assert len(nodes) == 2
    open_task = [n for n in nodes if not n.fm["done"]][0]
    assert open_task.type == "task"
    assert open_task.fm["due"] == "2026-07-20"
    assert "Rinnova dominio" in open_task.title
    assert all(e.rel_type == "IN_PROJECT" for e in edges)
    assert edges[0].dst == "wiki/projects/Atlas.md"


def test_parse_board_without_due_date(tmp_path):
    _write(tmp_path, "wiki/projects/X.md", "---\ntype: project\n---\n# X\n")
    _write(tmp_path, "wiki/boards/X.md", "---\ntype: board\n---\n- [ ] Plain task\n")
    idx = {"x": "wiki/projects/X.md", "wiki/projects/x": "wiki/projects/X.md"}
    nodes, edges = parse_board(tmp_path / "wiki/boards/X.md", tmp_path, idx)
    assert nodes[0].fm["due"] is None


from graph.extract import extract


def test_extract_full_fixture_vault(tmp_path):
    _write(tmp_path, "wiki/people/Alice.md", "---\ntype: person\n---\n# Alice\nDaughter of [[wiki/people/Marco]].\n")
    _write(tmp_path, "wiki/people/Marco.md", "---\ntype: person\nrelated-people: [\"[[wiki/people/Alice]]\"]\n---\n# Marco\n")
    _write(tmp_path, "wiki/projects/Atlas.md", "---\ntype: project\n---\n# Atlas\n")
    _write(tmp_path, "wiki/boards/Atlas.md", "---\ntype: board\n---\n- [ ] Task one\n")
    nodes, edges = extract(tmp_path)
    ids = {n.id for n in nodes}
    assert "wiki/people/Alice.md" in ids
    assert "wiki/projects/Atlas.md" in ids
    assert any(n.type == "task" for n in nodes)
    rels = {(e.src, e.rel_type, e.dst) for e in edges}
    assert ("wiki/people/Marco.md", "RELATED_PERSON", "wiki/people/Alice.md") in rels
    assert ("wiki/people/Alice.md", "MENTIONS", "wiki/people/Marco.md") in rels
    # Board and project share a stem (Atlas) — exercise cross-file resolution
    # through the shared id_index: the board's task must resolve IN_PROJECT to the
    # actual project note, not to the board file itself.
    assert ("wiki/boards/Atlas.md#t1", "IN_PROJECT", "wiki/projects/Atlas.md") in rels
