import pytest

pytest.importorskip("sqlite_vec", reason="graph layer dependency: run the suite with scripts/graph/.venv/bin/python -m pytest tests")
pytest.importorskip("mcp", reason="graph layer dependency: run the suite with scripts/graph/.venv/bin/python -m pytest tests")

from pathlib import Path
from graph.store import open_db, upsert_node
from graph.extract import Node
from graph import mcp_server


def _seed_db(tmp_path):
    db_path = tmp_path / "graph.db"
    db = open_db(db_path)
    upsert_node(db, Node("wiki/people/Alice.md", "person", "Alice", {}, "Alice text", "h"))
    db.close()
    return db_path


def test_graph_search_tool_returns_hits(tmp_path, monkeypatch):
    db_path = _seed_db(tmp_path)
    monkeypatch.setattr(mcp_server.config, "DB_PATH", db_path)
    monkeypatch.setattr(mcp_server, "_embed_fn", lambda t: [0.0] * 1024)
    hits = mcp_server._search_impl("Alice", 5)
    assert hits[0]["id"] == "wiki/people/Alice.md"
    assert "body" not in hits[0]                 # compact hits: for the whole note, Read the id
    assert hits[0]["snippet"] == "Alice text"


def test_graph_rag_tool_returns_context(tmp_path, monkeypatch):
    # regression: the tool's `query` parameter shadowed the `query` module
    # → AttributeError: 'str' object has no attribute 'rag'
    db_path = _seed_db(tmp_path)
    monkeypatch.setattr(mcp_server.config, "DB_PATH", db_path)
    monkeypatch.setattr(mcp_server, "_embed_fn", lambda t: [0.0] * 1024)
    result = mcp_server.graph_rag("Alice")
    assert result["seeds"] == ["wiki/people/Alice.md"]
    assert "Alice" in result["context"]


def test_graph_neighbors_tool_returns_compact_nodes(tmp_path, monkeypatch):
    from graph.store import upsert_edge
    from graph.extract import Edge
    db_path = _seed_db(tmp_path)
    db = open_db(db_path)
    upsert_node(db, Node("wiki/projects/P.md", "project", "P", {}, "P text " * 1000, "h2"))
    upsert_edge(db, Edge("wiki/people/Alice.md", "wiki/projects/P.md", "RELATED_PROJECT", "frontmatter:related-projects"))
    db.close()
    monkeypatch.setattr(mcp_server.config, "DB_PATH", db_path)
    result = mcp_server.graph_neighbors("wiki/people/Alice.md")
    assert result["total"] == 1
    assert result["nodes"][0]["id"] == "wiki/projects/P.md"
    assert "body" not in result["nodes"][0]


def test_safe_node_id_rejects_traversal():
    with pytest.raises(ValueError):
        mcp_server._safe_node_id("../../etc/passwd")
    assert mcp_server._safe_node_id("wiki/people/Alice.md") == "wiki/people/Alice.md"
