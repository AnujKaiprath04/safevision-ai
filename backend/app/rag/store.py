"""Vector store (ChromaDB) for document chunks and incident summaries, plus a BM25 keyword index.

One collection holds both kinds; `meta.kind` tells them apart. The BM25 index is rebuilt from the
collection when its contents change (a version number bumped on every write), which is fine for
the corpus sizes here (thousands to tens of thousands of chunks).
"""

from __future__ import annotations

import threading
import time
from typing import Any

from rank_bm25 import BM25Okapi

from app.core.config import get_settings
from app.rag.models import tokenize
from app.rag.text import Chunk
from app.services.storage import root

COLLECTION = "safevision_knowledge"


class KnowledgeStore:
    def __init__(self, client: Any) -> None:
        self.client = client
        self.col = client.get_or_create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})
        self._bm25: tuple[tuple, BM25Okapi | None, list[str], list[str], list[dict]] | None = None
        self._version = 0
        self._lock = threading.Lock()

    # ---- writes ---------------------------------------------------------------------------

    def upsert(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
        if not chunks:
            return
        for i in range(0, len(chunks), 500):
            part = chunks[i : i + 500]
            self.col.upsert(
                ids=[c.id for c in part],
                documents=[c.text for c in part],
                metadatas=[c.meta for c in part],
                embeddings=embeddings[i : i + 500],
            )
        self._version += 1

    def delete_where(self, where: dict[str, Any]) -> None:
        self.col.delete(where=where)
        self._version += 1

    def count(self, where: dict[str, Any] | None = None) -> int:
        if where is None:
            return self.col.count()
        return len(self.col.get(where=where, include=[])["ids"])

    # ---- reads ----------------------------------------------------------------------------

    def dense(self, query_vec: list[float], k: int, where: dict[str, Any] | None = None) -> list[tuple[str, str, dict]]:
        n = self.col.count()
        if n == 0:
            return []
        res = self.col.query(query_embeddings=[query_vec], n_results=min(k, n), where=where)
        return list(zip(res["ids"][0], res["documents"][0], res["metadatas"][0], strict=True))

    def keyword(self, query: str, k: int, kind: str | None = None) -> list[tuple[str, str, dict]]:
        version, bm25, ids, docs, metas = self._bm25_index()
        if bm25 is None:
            return []
        scores = bm25.get_scores(tokenize(query))
        order = sorted(range(len(ids)), key=lambda i: -scores[i])
        out = []
        for i in order:
            if scores[i] <= 0 or len(out) >= k:
                break
            if kind is None or metas[i].get("kind") == kind:
                out.append((ids[i], docs[i], metas[i]))
        return out

    def _bm25_index(self) -> tuple[tuple, BM25Okapi | None, list[str], list[str], list[dict]]:
        key = (self._version, self.col.count(), int(time.time() // 60))
        with self._lock:
            if self._bm25 is None or self._bm25[0] != key:
                data = self.col.get(include=["documents", "metadatas"])
                ids, docs, metas = data["ids"], data["documents"] or [], data["metadatas"] or []
                bm25 = BM25Okapi([tokenize(d) for d in docs]) if docs else None
                self._bm25 = (key, bm25, ids, docs, metas)
            return self._bm25


_store: KnowledgeStore | None = None
_store_lock = threading.Lock()


def set_store(store: KnowledgeStore | None) -> None:
    global _store
    _store = store


def get_store() -> KnowledgeStore:
    global _store
    with _store_lock:
        if _store is None:
            import chromadb
            from chromadb.config import Settings as ChromaSettings

            opts = ChromaSettings(anonymized_telemetry=False)

            url = get_settings().chroma_url
            if url:
                from urllib.parse import urlparse

                u = urlparse(url)
                client = chromadb.HttpClient(
                    host=u.hostname or "localhost", port=u.port or 8000, ssl=u.scheme == "https", settings=opts
                )
            else:
                client = chromadb.PersistentClient(path=str(root() / "chroma"), settings=opts)
            _store = KnowledgeStore(client)
        return _store
