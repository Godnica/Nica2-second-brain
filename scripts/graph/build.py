#!/usr/bin/env python3
"""Rebuild the graph DB from the markdown vault. Full or incremental (content hash)."""
from __future__ import annotations
from pathlib import Path
import argparse
import fcntl
import datetime as dt
import shutil
import sqlite3
import subprocess
import tempfile

from . import config, store, embed as embed_mod
from .extract import extract


def _git_sha(vault_root: Path) -> str:
    try:
        return subprocess.check_output(["git", "-C", str(vault_root), "rev-parse", "HEAD"],
                                       stderr=subprocess.DEVNULL,
                                       text=True).strip()
    except Exception:
        return "unknown"


def build(vault_root: Path, db_path: Path, mode: str = "incremental", embed_fn=None) -> dict:
    if embed_fn is None:
        embed_fn = embed_mod.embed_one
    if mode != "full":
        return _build(vault_root, db_path, mode, embed_fn)
    # from scratch on a separate DB, then copied onto the real one in a single transaction: readers
    # during the build (minutes, because of embeddings) see the old DB, never an empty or partial one
    with tempfile.TemporaryDirectory(prefix="second-brain-graph-") as tmp:
        tmp_path = Path(tmp) / db_path.name
        result = _build(vault_root, tmp_path, mode, embed_fn)
        _swap_in(tmp_path, db_path)
    return result


def _swap_in(src_path: Path, db_path: Path) -> None:
    # backup API in one step (pages=-1): one transaction on the real DB, which stays in WAL mode.
    # No file rename: with open readers the old DB's -wal file would end up on the new one.
    src = sqlite3.connect(str(src_path))
    try:
        dst = sqlite3.connect(str(db_path))
        try:
            src.backup(dst)
            return
        except sqlite3.DatabaseError:
            pass   # real DB unreadable (corrupt): nothing to protect, overwrite it
        finally:
            dst.close()
    finally:
        src.close()
    for suffix in ("", "-wal", "-shm"):
        Path(str(db_path) + suffix).unlink(missing_ok=True)
    shutil.copyfile(src_path, db_path)


def _build(vault_root: Path, db_path: Path, mode: str, embed_fn) -> dict:
    db = store.open_db(db_path)
    prior = store.node_hashes(db)
    nodes, edges = extract(vault_root)
    current_ids = {n.id for n in nodes}
    stale = set(prior) - current_ids
    for sid in stale:
        store.delete_node(db, sid)
    changed_ids: list[str] = []
    node_by_id = {}
    for node in nodes:
        node_by_id[node.id] = node
        if store.upsert_node(db, node):
            changed_ids.append(node.id)
    store.replace_edges(db, edges)
    embedded = 0
    if getattr(db, "vec_enabled", False):
        targets = changed_ids if mode == "incremental" else [n.id for n in nodes]
        for nid in targets:
            node = node_by_id.get(nid)
            if node is None:
                continue
            try:
                vec = embed_fn(embed_mod.node_text(node))
                store.set_embedding(db, nid, vec)
                embedded += 1
            except Exception:
                pass   # Ollama down → skip the embedding, lexical search still works
    db.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('model', ?)", (config.EMBED_MODEL,))
    db.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('built_at', ?)",
               (dt.datetime.now().isoformat(timespec="seconds"),))
    db.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('git_sha', ?)", (_git_sha(vault_root),))
    db.commit()
    db.close()
    return {"nodes": len(nodes), "changed": len(changed_ids), "embedded": embedded}


def main() -> None:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--full", action="store_true")
    g.add_argument("--incremental", action="store_true")
    args = ap.parse_args()
    mode = "full" if args.full else "incremental"
    # one build at a time (the Stop hook can fire while a cron build runs): a second one exits,
    # the next turn's incremental build picks up whatever it missed
    lock = config.DB_PATH.with_suffix(".lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("[graph] another build is running, skipped")
        return
    result = build(config.VAULT_ROOT, config.DB_PATH, mode=mode)
    print(f"[graph] {mode}: {result}")


if __name__ == "__main__":
    main()
