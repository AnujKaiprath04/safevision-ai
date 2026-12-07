"""Indexing jobs (run in the Celery worker): uploaded documents and incident summaries.

These use the synchronous PyMongo client, like the vision worker, because Celery tasks are sync.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from bson import ObjectId

from app.core.logging import get_logger
from app.rag.models import get_models
from app.rag.store import KnowledgeStore, get_store
from app.rag.text import chunk_pages, extract_pages, incident_chunk
from app.services.storage import path_for

log = get_logger(__name__)
INCIDENT_BATCH = 256


def index_document(db: Any, doc_id: str, store: KnowledgeStore | None = None) -> int:
    """Extract, chunk, embed and store one uploaded document. Returns the number of chunks."""
    store = store or get_store()
    oid = ObjectId(doc_id)
    doc = db.documents.find_one({"_id": oid})
    if doc is None:
        return 0
    db.documents.update_one({"_id": oid}, {"$set": {"status": "indexing", "error": None}})
    try:
        pages = extract_pages(path_for(doc["file_key"]))
        chunks = chunk_pages(doc_id, doc["title"], pages)
        if not chunks:
            raise ValueError("No text found. Scanned PDFs need OCR first.")
        embedder, _ = get_models()
        vectors = embedder.embed_documents([c.text for c in chunks])
        store.delete_where({"doc_id": doc_id})
        store.upsert(chunks, vectors)
    except Exception as exc:  # noqa: BLE001 - the error is shown to the uploader
        log.exception("document_index_failed", doc=doc_id)
        db.documents.update_one({"_id": oid}, {"$set": {"status": "failed", "error": str(exc)[:300]}})
        return 0
    db.documents.update_one(
        {"_id": oid},
        {"$set": {"status": "ready", "pages": len(pages), "chunks": len(chunks), "indexed_at": datetime.now(UTC)}},
    )
    log.info("document_indexed", doc=doc_id, pages=len(pages), chunks=len(chunks))
    return len(chunks)


def index_incidents(db: Any, store: KnowledgeStore | None = None, limit: int = 5000) -> int:
    """Index incidents that are new or changed since they were last indexed. Returns how many."""
    store = store or get_store()
    embedder, _ = get_models()
    query = {"$or": [{"indexed_at": None}, {"$expr": {"$gt": ["$updated_at", "$indexed_at"]}}]}
    projection = {"bbox": 0, "person_bbox": 0, "risk": 0, "xai": 0, "timings": 0, "delivery": 0}
    done = 0
    while done < limit:
        batch = list(db.incidents.find(query, projection=projection).sort("detected_at", 1).limit(INCIDENT_BATCH))
        if not batch:
            break
        chunks = [incident_chunk(d) for d in batch]
        store.upsert(chunks, embedder.embed_documents([c.text for c in chunks]))
        # max(now, updated_at): an updated_at slightly in the future (clock skew) must not re-select it forever.
        db.incidents.update_many(
            {"_id": {"$in": [d["_id"] for d in batch]}},
            [{"$set": {"indexed_at": {"$max": [datetime.now(UTC), {"$ifNull": ["$updated_at", None]}]}}}],
        )
        done += len(batch)
    if done:
        log.info("incidents_indexed", count=done)
    return done


def remove_document(doc_id: str, store: KnowledgeStore | None = None) -> None:
    (store or get_store()).delete_where({"doc_id": doc_id})
