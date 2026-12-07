"""Hybrid retrieval: BM25 keywords + dense vectors, fused with Reciprocal Rank Fusion, then a cross-encoder rerank.

Modes (used by the evaluation script to compare):
- "dense":  vector search only
- "hybrid": BM25 + dense fused with RRF (k=60)
- "hybrid_rerank" (default): hybrid, then the top candidates are rescored by the reranker
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from app.rag.models import get_models
from app.rag.store import KnowledgeStore, get_store

Mode = Literal["dense", "hybrid", "hybrid_rerank"]
RRF_K = 60
CANDIDATES = 20


@dataclass
class Hit:
    id: str
    text: str
    meta: dict[str, Any]
    score: float
    ranks: dict[str, int] = field(default_factory=dict)  # where it ranked in each list (for the paper / debugging)


def rrf(lists: dict[str, list[tuple[str, str, dict]]], k: int = RRF_K) -> list[Hit]:
    fused: dict[str, Hit] = {}
    for name, items in lists.items():
        for rank, (cid, text, meta) in enumerate(items, start=1):
            hit = fused.setdefault(cid, Hit(cid, text, meta, 0.0))
            hit.score += 1.0 / (k + rank)
            hit.ranks[name] = rank
    return sorted(fused.values(), key=lambda h: -h.score)


def retrieve(
    query: str, k: int = 6, mode: Mode = "hybrid_rerank", kind: str | None = None, store: KnowledgeStore | None = None
) -> list[Hit]:
    store = store or get_store()
    embedder, reranker = get_models()
    where = {"kind": kind} if kind else None
    dense = store.dense(embedder.embed_query(query), CANDIDATES, where)
    if mode == "dense":
        return [Hit(i, t, m, 1.0 / (RRF_K + r), {"dense": r}) for r, (i, t, m) in enumerate(dense[:k], start=1)]
    fused = rrf({"bm25": store.keyword(query, CANDIDATES, kind), "dense": dense})
    if mode == "hybrid" or not fused:
        return fused[:k]
    pool = fused[:CANDIDATES]
    for hit, s in zip(pool, reranker.scores(query, [h.text for h in pool]), strict=True):
        hit.ranks["fused"] = pool.index(hit) + 1
        hit.score = s
    return sorted(pool, key=lambda h: -h.score)[:k]
