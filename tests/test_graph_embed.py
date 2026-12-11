import pytest

pytest.importorskip("requests", reason="graph layer dependency: pip install -r scripts/graph/requirements.txt")

from graph.extract import Node
from graph import embed, config


def test_node_text_combines_title_and_body():
    n = Node(id="x.md", type="person", title="Marco", fm={}, body="Alice's brother", content_hash="h")
    txt = embed.node_text(n)
    assert "Marco" in txt and "brother" in txt


def test_node_text_truncates_to_embed_max_chars():
    n = Node(id="y.md", type="note", title="Long", fm={}, body="x" * 20000, content_hash="h")
    txt = embed.node_text(n)
    assert len(txt) <= config.EMBED_MAX_CHARS


def test_embed_one_posts_to_ollama(monkeypatch):
    calls = {}

    class FakeResp:
        def raise_for_status(self): pass
        def json(self): return {"embedding": [0.1] * 1024}

    def fake_post(url, json, timeout):
        calls["url"] = url
        calls["model"] = json["model"]
        calls["prompt"] = json["prompt"]
        return FakeResp()

    monkeypatch.setattr(embed.requests, "post", fake_post)
    vec = embed.embed_one("hello")
    assert len(vec) == 1024
    assert calls["model"] == "mxbai-embed-large"
    assert calls["url"].endswith("/api/embeddings")
    assert calls["prompt"] == "hello"
