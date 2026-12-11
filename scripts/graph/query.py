"""GraphRAG: hybrid search (RRF), multi-hop traversal, structured queries, context assembly."""
from __future__ import annotations
from collections import Counter
from typing import Callable
import json as _json
import re

from . import config, store

_PREAMBLE_RE = re.compile(r"^## For future Claude[ \t]*\n(.*?)(?=^#{1,6} |\Z)", re.M | re.S)


def _deweight_factor(node_id: str) -> float:
    if node_id.startswith(config.DEWEIGHT_PREFIXES):
        return config.DEWEIGHT_FACTOR
    return 1.0


def rrf_fuse(rankings: dict[str, list[str]], k_rrf: int, weights: dict[str, float],
             deweight: Callable[[str], float]) -> list[tuple[str, float]]:
    scores: dict[str, float] = {}
    for source, ids in rankings.items():
        w = weights.get(source, 1.0)
        for rank, nid in enumerate(ids):
            scores[nid] = scores.get(nid, 0.0) + w / (k_rrf + rank + 1)
    for nid in scores:
        scores[nid] *= deweight(nid)
    return sorted(scores.items(), key=lambda kv: kv[1], reverse=True)


def search(db, query_text: str, embed_fn: Callable[[str], list[float]] | None = None,
           k: int = config.SEARCH_K) -> list[dict]:
    lex = [nid for nid, _ in store.lexical(db, query_text, k * 2)]
    sem: list[str] = []
    if getattr(db, "vec_enabled", False):
        if embed_fn is None:
            from . import embed as _embed
            embed_fn = _embed.embed_one
        try:
            qvec = embed_fn(query_text)
            sem = [nid for nid, _ in store.knn(db, qvec, k * 2)]
        except Exception:
            sem = []   # graceful degradation: lexical only
    fused = rrf_fuse({"lexical": lex, "semantic": sem}, config.RRF_K,
                     config.RRF_WEIGHTS, _deweight_factor)
    out = []
    for nid, score in fused[:k]:
        node = store.get_node(db, nid)
        if node:
            node["score"] = score
            out.append(node)
    return out


def _terms(query_text: str) -> set[str]:
    # same tokenization as store._fts_query (alphanumerics), lowercased
    return {t.lower() for t in "".join(c if c.isalnum() else " " for c in query_text).split()
            if len(t) > 1}


def _clip(text: str, start: int, width: int, max_snap: int = 30) -> str:
    end = start + width
    if start > 0:
        sp = text.find(" ", start, start + max_snap)
        if sp != -1:
            start = sp + 1
    if end < len(text):
        sp = text.rfind(" ", end - max_snap, end)
        if sp > start:
            end = sp
    return ("…" if start > 0 else "") + text[start:end] + ("…" if end < len(text) else "")


def _snippet(body: str, query_text: str, width: int = config.HIT_SNIPPET_CHARS) -> str:
    """Window of `width` chars with the most distinct query terms (prefix match, like FTS5);
    without a literal match (semantic-only hit) the `## For future Claude` preamble."""
    text = " ".join(body.split())
    lower = text.lower()
    hits = sorted((m.start(), t) for t in _terms(query_text)
                  for m in re.finditer(r"(?<![^\W_])" + re.escape(t), lower))
    if not hits:
        m = _PREAMBLE_RE.search(body)
        return _clip(" ".join(m.group(1).split()) if m else text, 0, width)
    # sliding window over sorted matches: the window [pos, pos+width) with the most distinct terms
    best_n, best_pos, counts, j = 0, hits[0][0], Counter(), 0
    for pos, term in hits:
        while j < len(hits) and hits[j][0] < pos + width:
            counts[hits[j][1]] += 1
            j += 1
        if len(counts) > best_n:
            best_n, best_pos = len(counts), pos
        counts[term] -= 1
        if not counts[term]:
            del counts[term]
    return _clip(text, max(0, best_pos - width // 5), width)


def _slim_fm(fm: dict) -> dict:
    out = {}
    for key, value in fm.items():
        if key in config.HIT_FM_DROP or value is None or value == "":
            continue
        if isinstance(value, list):
            if key not in config.HIT_FM_LISTS:
                continue
            value = [str(v) for v in value]
        elif isinstance(value, str):
            if len(value) > config.HIT_FM_MAX_CHARS:
                value = value[:config.HIT_FM_MAX_CHARS - 1] + "…"
        elif not isinstance(value, (bool, int, float)):
            continue
        out[key] = value
    return out


def compact_hit(node: dict, query_text: str = "", width: int = config.HIT_SNIPPET_CHARS) -> dict:
    """Compact result for a node: id, type, title, score (if any), scalar frontmatter,
    snippet. Never the body. Without a query the snippet is the preamble."""
    title = node["title"] or ""
    if len(title) > config.HIT_TITLE_MAX_CHARS:
        title = title[:config.HIT_TITLE_MAX_CHARS - 1] + "…"
    hit = {"id": node["id"], "type": node["type"], "title": title}
    if "score" in node:
        hit["score"] = round(node["score"], 4)
    hit["fm"] = _slim_fm(node.get("fm") or {})
    hit["snippet"] = _snippet(node.get("body") or "", query_text, width)
    return hit


def search_hits(db, query_text: str, embed_fn: Callable[[str], list[float]] | None = None,
                k: int = config.SEARCH_K) -> list[dict]:
    return [compact_hit(n, query_text) for n in search(db, query_text, embed_fn=embed_fn, k=k)]


def _neighbor_depths(db, node_id: str, hops: int,
                     rel_types: list[str] | None) -> list[tuple[str, int]]:
    """(id, minimum distance) of the neighbors that exist as nodes, nearest first."""
    rel_types = rel_types or []
    rel_clause = (f"AND e.rel_type IN ({','.join('?' for _ in rel_types)})"
                  if rel_types else "")
    sql = f"""
    WITH RECURSIVE nbr(id, depth) AS (
      SELECT ?, 0
      UNION
      SELECT e.dst, n.depth + 1 FROM edges e JOIN nbr n ON e.src = n.id
        WHERE n.depth < ? {rel_clause}
      UNION
      SELECT e.src, n.depth + 1 FROM edges e JOIN nbr n ON e.dst = n.id
        WHERE n.depth < ? {rel_clause}
    )
    SELECT id, MIN(depth) AS depth FROM nbr
      WHERE id != ? AND id IN (SELECT id FROM nodes)
      GROUP BY id ORDER BY depth, id
    """
    params = [node_id, hops, *rel_types, hops, *rel_types, node_id]
    return [(r["id"], r["depth"]) for r in db.execute(sql, params).fetchall()]


def neighbors(db, node_id: str, hops: int = config.HOPS_DEFAULT,
              rel_types: list[str] | None = None) -> list[dict]:
    out = []
    for nid, _ in _neighbor_depths(db, node_id, hops, rel_types):
        node = store.get_node(db, nid)
        if node:
            out.append(node)
    return out


def neighbor_hits(db, node_id: str, hops: int = config.HOPS_DEFAULT,
                  rel_types: list[str] | None = None,
                  limit: int = config.NEIGHBORS_LIMIT) -> dict:
    """Result of graph_neighbors: at most `limit` compact neighbors (snippet = preamble),
    nearest first and, at equal distance, tasks/docs/daily/logs last; `total` says how many
    there are in all."""
    def tail_rank(nid: str) -> int:
        if "#" in nid:
            return 1
        return next((i + 2 for i, p in enumerate(config.NEIGHBORS_LAST_PREFIXES)
                     if nid.startswith(p)), 0)
    found = sorted(_neighbor_depths(db, node_id, hops, rel_types),
                   key=lambda nd: (nd[1], tail_rank(nd[0]), nd[0]))
    nodes = []
    for nid, depth in found[:limit]:
        node = store.get_node(db, nid)
        if node:
            hit = compact_hit(node, width=config.NEIGHBORS_SNIPPET_CHARS)
            nodes.append({**hit, "depth": depth})
    return {"total": len(found), "nodes": nodes}


def structured(db, spec: dict) -> list[dict]:
    where = []
    params: list = []
    if "type" in spec:
        where.append("n.type = ?")
        params.append(spec["type"])
    if "status" in spec:
        where.append("json_extract(n.fm_json, '$.status') = ?")
        params.append(spec["status"])
    if "done" in spec:
        where.append("json_extract(n.fm_json, '$.done') = ?")
        params.append(1 if spec["done"] else 0)
    if "due_before" in spec:
        where.append("json_extract(n.fm_json, '$.due') IS NOT NULL "
                     "AND json_extract(n.fm_json, '$.due') < ?")
        params.append(spec["due_before"])
    join = ""
    if "in_project" in spec:
        join = "JOIN edges e ON e.src = n.id AND e.rel_type = 'IN_PROJECT' AND e.dst = ?"
        params.insert(0, spec["in_project"])
    clause = ("WHERE " + " AND ".join(where)) if where else ""
    sql = f"SELECT n.id, n.type, n.title, n.fm_json FROM nodes n {join} {clause}"
    rows = db.execute(sql, params).fetchall()
    return [{"id": r["id"], "type": r["type"], "title": r["title"],
             "fm": _json.loads(r["fm_json"] or "{}")} for r in rows]


def rag(db, query_text: str, embed_fn=None, k: int = 5, hops: int = 1,
        max_chars: int = 6000) -> dict:
    seeds = search(db, query_text, embed_fn=embed_fn, k=k)
    seed_ids = [s["id"] for s in seeds]
    collected: dict[str, dict] = {s["id"]: s for s in seeds}
    for sid in seed_ids:
        for nb in neighbors(db, sid, hops=hops):
            collected.setdefault(nb["id"], nb)
    # seeds first, then neighbors, in discovery order
    ordered = seeds + [collected[i] for i in collected if i not in seed_ids]
    parts, total = [], 0
    for node in ordered:
        block = f"## {node['title']} ({node['id']})\n{node.get('body', '')}\n"
        if total + len(block) > max_chars:
            break
        parts.append(block)
        total += len(block)
    slim_nodes = [{k: v for k, v in node.items() if k != "body"} for node in ordered]
    return {"seeds": seed_ids, "context": "\n".join(parts), "nodes": slim_nodes}
