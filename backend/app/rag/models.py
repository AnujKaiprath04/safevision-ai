"""Embedding and reranking models behind small interfaces, so tests can swap in fakes.

Production uses fastembed (ONNX Runtime, no PyTorch): BAAI/bge-small-en-v1.5 for embeddings and
Xenova/ms-marco-MiniLM-L-12-v2 as the cross-encoder (RERANK_MODEL can switch to BAAI/bge-reranker-base).
Both download from Hugging Face on first use and are cached under STORAGE_DIR/models.
"""

from __future__ import annotations

import hashlib
import math
import re
import threading
from functools import lru_cache
from typing import Protocol

from app.core.config import get_settings
from app.services.storage import root

BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


class Embedder(Protocol):
    name: str

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class Reranker(Protocol):
    name: str

    def scores(self, query: str, texts: list[str]) -> list[float]: ...


class FastEmbedEmbedder:  # pragma: no cover - needs the downloaded model (CI smoke job)
    def __init__(self, model: str) -> None:
        from fastembed import TextEmbedding

        self.name = model
        self._model = TextEmbedding(model_name=model, cache_dir=str(root() / "models"))
        self._lock = threading.Lock()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        with self._lock:
            return [v.tolist() for v in self._model.embed(texts, batch_size=32)]

    def embed_query(self, text: str) -> list[float]:
        prefix = BGE_QUERY_PREFIX if "bge" in self.name.lower() else ""
        with self._lock:
            return next(iter(self._model.embed([prefix + text]))).tolist()


class FastEmbedReranker:  # pragma: no cover - needs the downloaded model (CI smoke job)
    def __init__(self, model: str) -> None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        self.name = model
        self._model = TextCrossEncoder(model_name=model, cache_dir=str(root() / "models"))
        self._lock = threading.Lock()

    def scores(self, query: str, texts: list[str]) -> list[float]:
        with self._lock:
            return [float(s) for s in self._model.rerank(query, texts)]


class HashingEmbedder:
    """Deterministic bag-of-words hashing vectors. For tests and offline development only."""

    name = "hashing-test-embedder"

    def __init__(self, dim: int = 256) -> None:
        self.dim = dim

    def _vec(self, text: str) -> list[float]:
        v = [0.0] * self.dim
        for tok in tokenize(text):
            h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
            v[h % self.dim] += 1.0 if (h >> 8) % 2 else -1.0
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / n for x in v]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)


class OverlapReranker:
    """Token-overlap scorer. For tests and offline development only."""

    name = "overlap-test-reranker"

    def scores(self, query: str, texts: list[str]) -> list[float]:
        q = set(tokenize(query))
        return [len(q & set(tokenize(t))) / (len(q) or 1) for t in texts]


STOPWORDS = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "has",
        "have",
        "how",
        "in",
        "is",
        "it",
        "its",
        "of",
        "on",
        "or",
        "that",
        "the",
        "this",
        "to",
        "was",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "with",
        "did",
        "do",
        "does",
    ]
)


def tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOPWORDS]


_override: tuple[Embedder, Reranker] | None = None


def set_models(embedder: Embedder, reranker: Reranker) -> None:
    """Tests (and offline demos) install fake models here."""
    global _override
    _override = (embedder, reranker)
    _default_models.cache_clear()


@lru_cache
def _default_models() -> tuple[Embedder, Reranker]:  # pragma: no cover
    s = get_settings()
    return FastEmbedEmbedder(s.embed_model), FastEmbedReranker(s.rerank_model)


def reset_models() -> None:
    global _override
    _override = None


def get_models() -> tuple[Embedder, Reranker]:
    return _override or _default_models()
