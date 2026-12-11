#!/usr/bin/env python3
"""MCP server 'second-brain-graph': exposes the derived graph to Claude as read-only tools."""
from __future__ import annotations
from mcp.server.fastmcp import FastMCP

from . import config, store, query
from . import embed as _embed

mcp = FastMCP("second-brain-graph")
_embed_fn = _embed.embed_one


def _safe_node_id(nid: str) -> str:
    if ".." in nid or nid.startswith("/"):
        raise ValueError(f"invalid node id: {nid}")
    return nid


def _db():
    return store.open_db(config.DB_PATH)


def _search_impl(query_text: str, limit: int) -> list[dict]:
    db = _db()
    try:
        return query.search_hits(db, query_text, embed_fn=_embed_fn, k=limit)
    finally:
        db.close()


@mcp.tool()
def graph_search(query: str, limit: int = 10) -> list[dict]:
    """Hybrid search (BM25 + semantic) over the vault. Returns compact hits: id, type, title,
    score, fm (scalar frontmatter) and snippet (~300 chars around the match), never the body.
    For the whole note, Read the id (for board tasks, the path before '#')."""
    return _search_impl(query, limit)


@mcp.tool()
def graph_neighbors(node_id: str, hops: int = 1, rel_types: list[str] | None = None,
                    limit: int = config.NEIGHBORS_LIMIT) -> dict:
    """Multi-hop neighborhood of a node in the graph (undirected traversal). Returns
    {total, nodes}: at most `limit` compact nodes (id, type, title, fm, preamble snippet, depth),
    nearest first and tasks/docs/daily/logs last, never the body. If total exceeds limit, raise
    limit or filter with rel_types. For the whole note, Read the id."""
    db = _db()
    try:
        return query.neighbor_hits(db, _safe_node_id(node_id), hops=hops,
                                   rel_types=rel_types, limit=limit)
    finally:
        db.close()


@mcp.tool()
def graph_query(spec: dict) -> list[dict]:
    """Structured query: whitelisted filters type/status/done/in_project/due_before (AND)."""
    db = _db()
    try:
        return query.structured(db, spec)
    finally:
        db.close()


def _rag_impl(query_text: str) -> dict:
    db = _db()
    try:
        return query.rag(db, query_text, embed_fn=_embed_fn)
    finally:
        db.close()


@mcp.tool()
def graph_rag(query: str) -> dict:
    """Full GraphRAG: seeds from hybrid search + neighborhood expansion → assembled context."""
    return _rag_impl(query)


if __name__ == "__main__":
    mcp.run()
