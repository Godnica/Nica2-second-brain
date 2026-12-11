"""Graph DB: derived schema, idempotent upsert, lexical (FTS5) and vector search."""
from __future__ import annotations
from pathlib import Path
import json
import sqlite3

from . import config

try:
    import sqlite_vec
    _HAS_VEC = True
except ImportError:
    _HAS_VEC = False


class _Connection(sqlite3.Connection):
    """Minimal subclass: sqlite3.Connection has no __dict__, needed to set the custom
    vec_enabled attribute on the returned instance."""


def open_db(db_path: Path, dim: int = config.EMBED_DIM) -> sqlite3.Connection:
    db = sqlite3.connect(str(db_path), factory=_Connection)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA busy_timeout=5000")
    db.vec_enabled = False
    if _HAS_VEC:
        try:
            db.enable_load_extension(True)
            sqlite_vec.load(db)
            db.enable_load_extension(False)
            db.vec_enabled = True
        except Exception:
            db.vec_enabled = False
    _init_schema(db, dim)
    return db


def _init_schema(db: sqlite3.Connection, dim: int) -> None:
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS nodes (
          id TEXT PRIMARY KEY, type TEXT, title TEXT,
          fm_json TEXT, body TEXT, content_hash TEXT
        );
        CREATE TABLE IF NOT EXISTS edges (
          src TEXT, dst TEXT, rel_type TEXT, source_field TEXT, context TEXT,
          PRIMARY KEY (src, dst, rel_type, source_field)
        );
        CREATE INDEX IF NOT EXISTS idx_edges_src ON edges(src);
        CREATE INDEX IF NOT EXISTS idx_edges_dst ON edges(dst);
        CREATE VIRTUAL TABLE IF NOT EXISTS nodes_fts
          USING fts5(id UNINDEXED, title, body);
        CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
        """
    )
    if getattr(db, "vec_enabled", False):
        db.execute(
            f"CREATE VIRTUAL TABLE IF NOT EXISTS vec_nodes "
            f"USING vec0(node_id TEXT PRIMARY KEY, embedding float[{dim}])"
        )
    db.commit()


def upsert_node(db: sqlite3.Connection, node) -> bool:
    cur = db.execute("SELECT content_hash FROM nodes WHERE id = ?", (node.id,))
    row = cur.fetchone()
    if row and row["content_hash"] == node.content_hash:
        return False
    db.execute(
        "INSERT INTO nodes(id, type, title, fm_json, body, content_hash) "
        "VALUES (?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
        "type=excluded.type, title=excluded.title, fm_json=excluded.fm_json, "
        "body=excluded.body, content_hash=excluded.content_hash",
        (node.id, node.type, node.title, json.dumps(node.fm, ensure_ascii=False, default=str),
         node.body, node.content_hash),
    )
    db.execute("DELETE FROM nodes_fts WHERE id = ?", (node.id,))
    db.execute("INSERT INTO nodes_fts(id, title, body) VALUES (?,?,?)",
               (node.id, node.title, node.body))
    db.commit()
    return True


def upsert_edge(db: sqlite3.Connection, edge) -> None:
    db.execute(
        "INSERT OR IGNORE INTO edges(src, dst, rel_type, source_field, context) "
        "VALUES (?,?,?,?,?)",
        (edge.src, edge.dst, edge.rel_type, edge.source_field, edge.context),
    )
    db.commit()


def delete_node(db: sqlite3.Connection, node_id: str) -> None:
    db.execute("DELETE FROM nodes WHERE id = ?", (node_id,))
    db.execute("DELETE FROM nodes_fts WHERE id = ?", (node_id,))
    if getattr(db, "vec_enabled", False):
        db.execute("DELETE FROM vec_nodes WHERE node_id = ?", (node_id,))
    db.commit()


def replace_edges(db: sqlite3.Connection, edges) -> None:
    # one transaction: readers during the rebuild (WAL) see the old edges until the commit,
    # never a partial graph; if the insert fails the old edges stay
    with db:
        db.execute("DELETE FROM edges")
        db.executemany(
            "INSERT OR IGNORE INTO edges(src, dst, rel_type, source_field, context) "
            "VALUES (?,?,?,?,?)",
            ((e.src, e.dst, e.rel_type, e.source_field, e.context) for e in edges),
        )


def node_hashes(db: sqlite3.Connection) -> dict[str, str]:
    return {r["id"]: r["content_hash"] for r in db.execute("SELECT id, content_hash FROM nodes")}


def get_node(db: sqlite3.Connection, node_id: str) -> dict | None:
    r = db.execute("SELECT id, type, title, fm_json, body FROM nodes WHERE id = ?",
                   (node_id,)).fetchone()
    if not r:
        return None
    return {"id": r["id"], "type": r["type"], "title": r["title"],
            "fm": json.loads(r["fm_json"] or "{}"), "body": r["body"]}


def lexical(db: sqlite3.Connection, query: str, k: int) -> list[tuple[str, float]]:
    # bm25(): lower values = more relevant. Sort ascending.
    rows = db.execute(
        "SELECT id, bm25(nodes_fts) AS score FROM nodes_fts "
        "WHERE nodes_fts MATCH ? ORDER BY score LIMIT ?",
        (_fts_query(query), k),
    ).fetchall()
    return [(r["id"], r["score"]) for r in rows]


def _fts_query(query: str) -> str:
    # safe tokenization: every term as an OR-ed prefix, no injected FTS syntax
    terms = [t for t in "".join(c if c.isalnum() else " " for c in query).split() if t]
    return " OR ".join(f'"{t}"*' for t in terms) if terms else '""'


def set_embedding(db: sqlite3.Connection, node_id: str, vec: list[float]) -> None:
    if not getattr(db, "vec_enabled", False):
        return
    blob = sqlite_vec.serialize_float32(vec)
    # vec0 virtual tables do not support "ON CONFLICT ... DO UPDATE" (sqlite-vec
    # raises "UPSERT not implemented for virtual table"): UPDATE, then INSERT if no
    # row was touched, to get upsert semantics.
    cur = db.execute("UPDATE vec_nodes SET embedding = ? WHERE node_id = ?", (blob, node_id))
    if cur.rowcount == 0:
        db.execute("INSERT INTO vec_nodes(node_id, embedding) VALUES (?, ?)", (node_id, blob))
    db.commit()


def knn(db: sqlite3.Connection, vec: list[float], k: int) -> list[tuple[str, float]]:
    if not getattr(db, "vec_enabled", False):
        return []
    blob = sqlite_vec.serialize_float32(vec)
    rows = db.execute(
        "SELECT node_id, distance FROM vec_nodes "
        "WHERE embedding MATCH ? ORDER BY distance LIMIT ?",
        (blob, k),
    ).fetchall()
    return [(r["node_id"], r["distance"]) for r in rows]
