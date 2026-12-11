import pytest

pytest.importorskip("sqlite_vec", reason="graph layer dependency: run the suite with scripts/graph/.venv/bin/python -m pytest tests")

from pathlib import Path
import textwrap
from graph.build import build
from graph.store import open_db


def _write(root, rel, content):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(textwrap.dedent(content), encoding="utf-8")


def test_full_build_then_incremental_reembeds_only_changed(tmp_path):
    vault = tmp_path / "vault"
    _write(vault, "wiki/people/Alice.md", "---\ntype: person\n---\n# Alice\nhi\n")
    _write(vault, "wiki/people/Bob.md", "---\ntype: person\n---\n# Bob\nyo\n")
    db_path = vault / "scripts" / "graph" / "graph.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)

    embedded = []
    fake = lambda text: (embedded.append(text) or [0.0] * 1024)

    r1 = build(vault, db_path, mode="full", embed_fn=fake)
    assert r1["nodes"] == 2
    assert r1["embedded"] == 2

    embedded.clear()
    r2 = build(vault, db_path, mode="incremental", embed_fn=fake)
    assert r2["embedded"] == 0            # nothing changed

    _write(vault, "wiki/people/Alice.md", "---\ntype: person\n---\n# Alice\nCHANGED\n")
    embedded.clear()
    r3 = build(vault, db_path, mode="incremental", embed_fn=fake)
    assert r3["embedded"] == 1            # only Alice re-embedded


def test_full_build_populates_searchable_db(tmp_path):
    vault = tmp_path / "vault"
    _write(vault, "wiki/concepts/Salmon.md", "---\ntype: concept\n---\n# Salmon\nquantification residual\n")
    db_path = vault / "scripts" / "graph" / "graph.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    build(vault, db_path, mode="full", embed_fn=lambda t: [0.0] * 1024)
    from graph import query
    db = open_db(db_path)
    res = query.search(db, "salmon", embed_fn=lambda t: [0.0] * 1024, k=3)
    assert res[0]["id"] == "wiki/concepts/Salmon.md"


def test_incremental_build_prunes_deleted_node_and_stale_edge(tmp_path):
    from graph import store

    vault = tmp_path / "vault"
    _write(vault, "wiki/people/Alice.md", "---\ntype: person\n---\n# Alice\n[[wiki/people/Bob]]\n")
    _write(vault, "wiki/people/Bob.md", "---\ntype: person\n---\n# Bob\nyo\n")
    db_path = vault / "scripts" / "graph" / "graph.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)

    fake = lambda text: [0.0] * 1024

    build(vault, db_path, mode="full", embed_fn=fake)

    (vault / "wiki" / "people" / "Bob.md").unlink()

    build(vault, db_path, mode="incremental", embed_fn=fake)

    db = open_db(db_path)
    assert store.get_node(db, "wiki/people/Bob.md") is None
    assert store.get_node(db, "wiki/people/Alice.md") is not None
    fts_count = db.execute(
        "SELECT count(*) AS c FROM nodes_fts WHERE id = ?", ("wiki/people/Bob.md",)
    ).fetchone()["c"]
    assert fts_count == 0
    edge_count = db.execute(
        "SELECT count(*) AS c FROM edges WHERE dst = ?", ("wiki/people/Bob.md",)
    ).fetchone()["c"]
    assert edge_count == 0
    if getattr(db, "vec_enabled", False):
        vec_count = db.execute(
            "SELECT count(*) FROM vec_nodes WHERE node_id = ?", ("wiki/people/Bob.md",)
        ).fetchone()[0]
        assert vec_count == 0


def test_full_build_keeps_old_db_visible_until_done(tmp_path):
    # regression: --full deleted graph.db and rebuilt it node by node; the
    # MCP server opens one connection per call and saw a partial DB during the build
    import sqlite3
    from graph import store

    vault = tmp_path / "vault"
    _write(vault, "wiki/people/Alice.md", "---\ntype: person\n---\n# Alice\nhi\n")
    db_path = vault / "scripts" / "graph" / "graph.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    build(vault, db_path, mode="full", embed_fn=lambda t: [0.0] * 1024)
    (vault / "wiki/people/Alice.md").unlink()
    _write(vault, "wiki/people/Bob.md", "---\ntype: person\n---\n# Bob\nyo\n")

    seen = []

    def embed_and_peek(text):                  # embeddings are the long phase of the build
        reader = open_db(db_path)
        seen.append(set(store.node_hashes(reader)))
        reader.close()
        return [0.0] * 1024

    build(vault, db_path, mode="full", embed_fn=embed_and_peek)
    assert seen == [{"wiki/people/Alice.md"}]   # during the build: the old DB
    reader = open_db(db_path)
    assert set(store.node_hashes(reader)) == {"wiki/people/Bob.md"}
    assert sqlite3.connect(db_path).execute("PRAGMA journal_mode").fetchone()[0] == "wal"


def test_full_build_replaces_unreadable_db(tmp_path):
    from graph import store

    vault = tmp_path / "vault"
    _write(vault, "wiki/people/Alice.md", "---\ntype: person\n---\n# Alice\nhi\n")
    db_path = vault / "scripts" / "graph" / "graph.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    db_path.write_bytes(b"not an sqlite database " * 200)
    build(vault, db_path, mode="full", embed_fn=lambda t: [0.0] * 1024)
    assert set(store.node_hashes(open_db(db_path))) == {"wiki/people/Alice.md"}
