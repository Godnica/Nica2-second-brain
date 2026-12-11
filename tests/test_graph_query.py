import pytest

pytest.importorskip("requests", reason="graph layer dependency: pip install -r scripts/graph/requirements.txt")

from graph.store import open_db, upsert_node, upsert_edge, set_embedding
from graph.extract import Node, Edge
from graph import query


def _n(nid, title, body, typ="concept"):
    return Node(id=nid, type=typ, title=title, fm={}, body=body, content_hash=nid + body)


def test_rrf_fuses_and_deweights():
    rankings = {"lexical": ["a.md", "wiki/logs/l.md"], "semantic": ["a.md", "b.md"]}
    def deweight(nid): return 0.3 if nid.startswith("wiki/logs/") else 1.0
    fused = query.rrf_fuse(rankings, k_rrf=60, weights={"lexical": 1.0, "semantic": 1.0},
                           deweight=deweight)
    ids = [nid for nid, _ in fused]
    assert ids[0] == "a.md"                       # appears top in both lists
    assert ids.index("b.md") < ids.index("wiki/logs/l.md")  # log de-weighted below b


def test_search_hybrid_returns_nodes(tmp_path):
    db = open_db(tmp_path / "t.db")
    upsert_node(db, _n("a.md", "Salmon", "quantification residual"))
    upsert_node(db, _n("b.md", "Family", "Marco brother"))
    if getattr(db, "vec_enabled", False):
        set_embedding(db, "a.md", [1.0] + [0.0] * 1023)
        set_embedding(db, "b.md", [0.0, 1.0] + [0.0] * 1022)
    results = query.search(db, "salmon", embed_fn=lambda t: [1.0] + [0.0] * 1023, k=5)
    assert results[0]["id"] == "a.md"
    assert "title" in results[0]


def test_neighbors_one_and_two_hops(tmp_path):
    db = open_db(tmp_path / "t.db")
    for nid in ["p.md", "a.md", "d.md"]:
        upsert_node(db, _n(nid, nid, nid))
    upsert_edge(db, Edge("a.md", "p.md", "RELATED_PROJECT", "frontmatter:related-projects"))
    upsert_edge(db, Edge("d.md", "p.md", "DECIDED_IN", "body"))
    one = {r["id"] for r in query.neighbors(db, "p.md", hops=1)}
    assert one == {"a.md", "d.md"}          # both point at p, undirected


def test_neighbors_rel_type_filter(tmp_path):
    db = open_db(tmp_path / "t.db")
    for nid in ["p.md", "a.md", "d.md"]:
        upsert_node(db, _n(nid, nid, nid))
    upsert_edge(db, Edge("a.md", "p.md", "RELATED_PROJECT", "frontmatter:related-projects"))
    upsert_edge(db, Edge("d.md", "p.md", "MENTIONS", "body"))
    filtered = {r["id"] for r in query.neighbors(db, "p.md", hops=1, rel_types=["RELATED_PROJECT"])}
    assert filtered == {"a.md"}


def test_neighbors_two_hop_depth_guard(tmp_path):
    db = open_db(tmp_path / "t.db")
    for nid in ["a.md", "b.md", "c.md"]:
        upsert_node(db, _n(nid, nid, nid))
    upsert_edge(db, Edge("a.md", "b.md", "LINK", "body"))
    upsert_edge(db, Edge("b.md", "c.md", "LINK", "body"))
    two_hop = {r["id"] for r in query.neighbors(db, "a.md", hops=2)}
    assert "c.md" in two_hop
    one_hop = {r["id"] for r in query.neighbors(db, "a.md", hops=1)}
    assert "c.md" not in one_hop


def test_neighbors_forward_direction_from_src(tmp_path):
    db = open_db(tmp_path / "t.db")
    for nid in ["seed.md", "x.md"]:
        upsert_node(db, _n(nid, nid, nid))
    upsert_edge(db, Edge("seed.md", "x.md", "LINK", "body"))
    one = {r["id"] for r in query.neighbors(db, "seed.md", hops=1)}
    assert "x.md" in one


def test_structured_open_tasks_in_project(tmp_path):
    db = open_db(tmp_path / "t.db")
    upsert_node(db, Node("wiki/projects/P.md", "project", "P", {}, "P", "h1"))
    upsert_node(db, Node("wiki/boards/P.md#t1", "task", "Open one", {"done": False, "due": "2026-07-20"}, "x", "h2"))
    upsert_node(db, Node("wiki/boards/P.md#t2", "task", "Done one", {"done": True, "due": None}, "x", "h3"))
    upsert_edge(db, Edge("wiki/boards/P.md#t1", "wiki/projects/P.md", "IN_PROJECT", "board"))
    upsert_edge(db, Edge("wiki/boards/P.md#t2", "wiki/projects/P.md", "IN_PROJECT", "board"))
    res = query.structured(db, {"type": "task", "done": False, "in_project": "wiki/projects/P.md"})
    ids = {r["id"] for r in res}
    assert ids == {"wiki/boards/P.md#t1"}


def test_rag_includes_seed_and_neighbor(tmp_path):
    db = open_db(tmp_path / "t.db")
    upsert_node(db, _n("wiki/projects/Atlas.md", "Atlas", "brain map project", "project"))
    upsert_node(db, _n("wiki/people/Tess.md", "Tess Brown", "collaborator on Atlas"))
    upsert_edge(db, Edge("wiki/people/Tess.md", "wiki/projects/Atlas.md", "RELATED_PROJECT", "frontmatter:related-projects"))
    out = query.rag(db, "brain", embed_fn=lambda t: [1.0] + [0.0] * 1023, k=3, hops=1)
    assert "wiki/projects/Atlas.md" in out["seeds"]
    assert "Atlas" in out["context"]
    assert "Tess Brown" in out["context"]      # pulled in via 1-hop neighbor


def test_rag_nodes_omit_body_to_avoid_duplicating_context(tmp_path):
    # the full text is already in "context" (truncated to max_chars); "nodes" with
    # the whole body duplicates it and bloats the MCP reply
    # (60k+ chars on a real query)
    db = open_db(tmp_path / "t.db")
    upsert_node(db, _n("wiki/projects/Atlas.md", "Atlas", "brain map project" * 50, "project"))
    out = query.rag(db, "brain", embed_fn=lambda t: [1.0] + [0.0] * 1023, k=3, hops=1)
    assert "body" not in out["nodes"][0]
    assert out["nodes"][0]["id"] == "wiki/projects/Atlas.md"
    assert out["nodes"][0]["title"] == "Atlas"
    assert "Atlas" in out["context"]      # the text is still in the assembled context


def test_search_hits_never_return_full_body(tmp_path):
    # regressione 2026-11-05: graph_search con limit 6 restituiva 52-85k char
    # (whole body of every node), beyond the tool output limit
    import json
    db = open_db(tmp_path / "t.db")
    body = "filler " * 2000 + "the graph layer uses local embeddings " + "tail " * 2000
    upsert_node(db, _n("wiki/concepts/Big.md", "Big", body))
    hits = query.search_hits(db, "embedding", embed_fn=lambda t: [1.0] + [0.0] * 1023, k=5)
    hit = hits[0]
    assert hit["id"] == "wiki/concepts/Big.md"
    assert set(hit) == {"id", "type", "title", "score", "fm", "snippet"}
    assert "embedding" in hit["snippet"]                     # window around the match, not the start
    assert len(hit["snippet"]) <= query.config.HIT_SNIPPET_CHARS + 2
    assert len(json.dumps(hits)) < 1000


def test_search_hits_rag_still_gets_body(tmp_path):
    # graph_rag assembles context from the body: compaction applies only to graph_search
    db = open_db(tmp_path / "t.db")
    upsert_node(db, _n("wiki/concepts/A.md", "A", "salmon quantification residual"))
    assert "body" in query.search(db, "salmon", embed_fn=lambda t: [1.0] + [0.0] * 1023)[0]


def test_compact_hit_snippet_prefers_window_with_most_terms():
    body = "salmon " + "x " * 400 + "salmon quantification residual " + "y " * 400
    node = {"id": "a.md", "type": "concept", "title": "A", "fm": {}, "body": body, "score": 0.1}
    snippet = query.compact_hit(node, "salmon residual")["snippet"]
    assert "salmon quantification residual" in snippet
    assert snippet.startswith("…") and snippet.endswith("…")


def test_compact_hit_falls_back_to_preamble_without_literal_match():
    # semantic-only hit: no query term in the text → preamble
    body = "# Note\n\n## For future Claude\n\nWhat the note is and why it matters.\n\n## Details\n\nother text"
    node = {"id": "a.md", "type": "concept", "title": "Nota", "fm": {}, "body": body, "score": 0.1}
    assert query.compact_hit(node, "zebra")["snippet"] == "What the note is and why it matters."


def test_compact_hit_slims_frontmatter_and_title():
    fm = {"type": "concept", "ai-first": True, "date": "2026-11-05", "status": "active",
          "done": False, "due": None, "tags": ["concept", "graph"],
          "sources": ["https://example.com/" + "a" * 200], "related-projects": ["[[wiki/projects/Atlas]]"],
          "topic": "t" * 500, "nested": {"a": 1}}
    node = {"id": "wiki/boards/P.md#t1", "type": "task", "title": "T" * 1000, "fm": fm,
            "body": "x", "score": 0.123456789}
    hit = query.compact_hit(node, "x")
    assert hit["fm"] == {"date": "2026-11-05", "status": "active", "done": False,
                         "tags": ["concept", "graph"],
                         "topic": "t" * (query.config.HIT_FM_MAX_CHARS - 1) + "…"}
    assert len(hit["title"]) == query.config.HIT_TITLE_MAX_CHARS
    assert hit["score"] == 0.1235


def test_neighbor_hits_compact_limited_and_ordered(tmp_path):
    # regression: graph_neighbors on a hub project (hundreds of neighbors at 1 hop)
    # returned megabytes of body; now compact nodes, at most `limit`, with the total
    db = open_db(tmp_path / "t.db")
    ids = ["p.md", "wiki/daily/d.md", "docs/x.md", "wiki/boards/B.md#t1", "wiki/concepts/c.md"]
    for nid in ids + ["wiki/ideas/two.md"]:
        upsert_node(db, _n(nid, nid, "## For future Claude\n\n" + "testo lungo " * 500))
    for nid in ids[1:] + ["missing.md"]:
        upsert_edge(db, Edge("p.md", nid, "LINK", "body"))
    upsert_edge(db, Edge("wiki/concepts/c.md", "wiki/ideas/two.md", "LINK", "body"))
    out = query.neighbor_hits(db, "p.md", hops=2, limit=4)
    assert out["total"] == 5                       # missing.md does not exist as a node: excluded
    # at equal distance: wiki/ notes first, then board tasks, docs/, daily
    assert [n["id"] for n in out["nodes"]] == ["wiki/concepts/c.md", "wiki/boards/B.md#t1",
                                               "docs/x.md", "wiki/daily/d.md"]
    first = out["nodes"][0]
    assert set(first) == {"id", "type", "title", "fm", "snippet", "depth"}   # niente body, niente score
    assert first["depth"] == 1
    assert len(first["snippet"]) <= query.config.NEIGHBORS_SNIPPET_CHARS + 2
    everything = query.neighbor_hits(db, "p.md", hops=2, limit=10)["nodes"]
    assert (everything[-1]["id"], everything[-1]["depth"]) == ("wiki/ideas/two.md", 2)
