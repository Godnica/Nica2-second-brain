import pytest

pytest.importorskip("sqlite_vec", reason="graph layer dependency: run the suite with scripts/graph/.venv/bin/python -m pytest tests")

import sqlite3
import sqlite_vec


def test_sqlite_vec_loads_and_creates_vec_table():
    db = sqlite3.connect(":memory:")
    db.enable_load_extension(True)
    sqlite_vec.load(db)
    db.enable_load_extension(False)
    db.execute("CREATE VIRTUAL TABLE t USING vec0(id TEXT PRIMARY KEY, embedding float[1024])")
    vec = sqlite_vec.serialize_float32([0.1] * 1024)
    db.execute("INSERT INTO t(id, embedding) VALUES (?, ?)", ("a", vec))
    rows = db.execute(
        "SELECT id, distance FROM t WHERE embedding MATCH ? ORDER BY distance LIMIT 1",
        (vec,),
    ).fetchall()
    assert rows[0][0] == "a"


from pathlib import Path
import graph.store as store
from graph.store import open_db, upsert_node, upsert_edge, node_hashes, get_node, lexical
from graph.extract import Node, Edge


def _node(nid, title, body, typ="concept"):
    return Node(id=nid, type=typ, title=title, fm={"status": "active"},
                body=body, content_hash=nid + title + body)


def test_upsert_node_reports_change(tmp_path):
    db = open_db(tmp_path / "t.db")
    assert upsert_node(db, _node("a.md", "Alpha", "hello")) is True   # new
    assert upsert_node(db, _node("a.md", "Alpha", "hello")) is False  # unchanged
    assert upsert_node(db, _node("a.md", "Alpha", "changed")) is True # changed


def test_lexical_search_matches_body(tmp_path):
    db = open_db(tmp_path / "t.db")
    upsert_node(db, _node("a.md", "Prostate atlas", "salmon quantification residual"))
    upsert_node(db, _node("b.md", "Family", "Marco is Alice brother"))
    hits = lexical(db, "salmon", 5)
    assert hits and hits[0][0] == "a.md"


def test_get_node_returns_frontmatter(tmp_path):
    db = open_db(tmp_path / "t.db")
    upsert_node(db, _node("a.md", "Alpha", "hi"))
    upsert_edge(db, Edge("a.md", "b.md", "MENTIONS", "body"))
    row = get_node(db, "a.md")
    assert row["type"] == "concept"
    assert row["fm"]["status"] == "active"


def test_open_db_degrades_when_vec_load_raises(tmp_path, monkeypatch):
    monkeypatch.setattr(
        store.sqlite_vec, "load",
        lambda db: (_ for _ in ()).throw(sqlite3.NotSupportedError("no ext")),
    )
    db = store.open_db(tmp_path / "t.db")
    assert db.vec_enabled is False              # degraded, no raise
    store.upsert_node(db, _node("a.md", "Alpha", "salmon"))   # FTS still works
    assert store.lexical(db, "salmon", 5)[0][0] == "a.md"


from graph.store import set_embedding, knn


def test_knn_returns_nearest_first(tmp_path):
    db = open_db(tmp_path / "t.db")
    if not getattr(db, "vec_enabled", False):
        import pytest
        pytest.skip("sqlite-vec not available")
    upsert_node(db, _node("a.md", "A", "a"))
    upsert_node(db, _node("b.md", "B", "b"))
    upsert_node(db, _node("c.md", "C", "c"))
    set_embedding(db, "a.md", [1.0] + [0.0] * 1023)
    set_embedding(db, "b.md", [0.0, 1.0] + [0.0] * 1022)
    set_embedding(db, "c.md", [0.9, 0.1] + [0.0] * 1022)
    hits = knn(db, [1.0] + [0.0] * 1023, 2)
    assert hits[0][0] == "a.md"
    assert {h[0] for h in hits} == {"a.md", "c.md"}


def test_set_embedding_updates_in_place_not_duplicate(tmp_path):
    import pytest
    db = open_db(tmp_path / "t.db")
    if not getattr(db, "vec_enabled", False):
        pytest.skip("sqlite-vec not available")
    upsert_node(db, _node("a.md", "A", "a"))
    vec_a = [1.0] + [0.0] * 1023
    vec_b = [0.0, 1.0] + [0.0] * 1022
    set_embedding(db, "a.md", vec_a)
    set_embedding(db, "a.md", vec_b)
    count = db.execute(
        "SELECT COUNT(*) FROM vec_nodes WHERE node_id='a.md'"
    ).fetchone()[0]
    assert count == 1  # updated in place, not duplicated
    hits = knn(db, vec_b, 1)
    assert hits[0][0] == "a.md"
    assert hits[0][1] == pytest.approx(0.0, abs=1e-6)  # new vector wins


def test_upsert_node_serializes_date_frontmatter(tmp_path):
    import datetime
    db = open_db(tmp_path / "t.db")
    node = Node(id="d.md", type="note", title="Dated", fm={"date": datetime.date(2026, 6, 10), "status": "active"},
                body="body", content_hash="d.md-hash")
    upsert_node(db, node)  # must not raise TypeError: date is not JSON serializable
    row = get_node(db, "d.md")
    assert row["fm"]["date"] == "2026-06-10"
    assert row["fm"]["status"] == "active"


def test_set_embedding_and_knn_noop_in_degraded_mode(tmp_path, monkeypatch):
    monkeypatch.setattr(
        store.sqlite_vec, "load",
        lambda db: (_ for _ in ()).throw(sqlite3.NotSupportedError("no ext")),
    )
    degraded_db = store.open_db(tmp_path / "t.db")
    assert degraded_db.vec_enabled is False
    assert store.set_embedding(degraded_db, "x.md", [0.0] * 1024) is None
    assert store.knn(degraded_db, [0.0] * 1024, 1) == []


def test_replace_edges_is_atomic_for_concurrent_readers(tmp_path):
    # regression: the rebuild emptied edges and re-inserted one edge per commit, so
    # graph_neighbors during a rebuild saw a partial graph
    db_path = tmp_path / "t.db"
    db = open_db(db_path)
    store.replace_edges(db, [Edge("a.md", f"old{i}.md", "LINK", "body") for i in range(3)])
    reader = open_db(db_path)
    seen = []

    def new_edges():
        for i in range(3):
            seen.append(reader.execute("SELECT count(*) FROM edges").fetchone()[0])
            yield Edge("a.md", f"new{i}.md", "LINK", "body")

    store.replace_edges(db, new_edges())
    assert seen == [3, 3, 3]                     # durante la sostituzione: gli archi vecchi
    assert {r[0] for r in reader.execute("SELECT dst FROM edges")} == {"new0.md", "new1.md", "new2.md"}


def test_replace_edges_keeps_old_edges_on_failure(tmp_path):
    db = open_db(tmp_path / "t.db")
    store.replace_edges(db, [Edge("a.md", "old.md", "LINK", "body")])

    def broken():
        yield Edge("a.md", "new.md", "LINK", "body")
        raise RuntimeError("estrazione fallita")

    with pytest.raises(RuntimeError):
        store.replace_edges(db, broken())
    assert [r[0] for r in db.execute("SELECT dst FROM edges")] == ["old.md"]
