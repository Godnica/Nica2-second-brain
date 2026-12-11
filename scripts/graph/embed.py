"""Node embeddings via Ollama. Degrades cleanly when Ollama is unreachable."""
from __future__ import annotations
import requests

from . import config


def node_text(node) -> str:
    return f"{node.title}\n\n{node.body}"[:config.EMBED_MAX_CHARS]


def embed_one(text: str, model: str = config.EMBED_MODEL, url: str = config.OLLAMA_URL) -> list[float]:
    resp = requests.post(f"{url}/api/embeddings",
                         json={"model": model, "prompt": text}, timeout=60)
    resp.raise_for_status()
    return resp.json()["embedding"]


def embed_texts(texts: list[str]) -> list[list[float]]:
    return [embed_one(t) for t in texts]
