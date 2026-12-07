"""Retrieval pieces: chunking, the store, RRF fusion, the three retrieval modes, and indexing jobs."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from bson import ObjectId
from pymongo import MongoClient

from app.core.config import get_settings
from app.rag import indexing
from app.rag.retriever import RRF_K, retrieve, rrf
from app.rag.text import CHUNK_CHARS, chunk_pages, extract_pages, incident_chunk
from tests import rag_fakes

SOP = Path(__file__).resolve().parents[1] / "demo" / "knowledge" / "site-safety-sop.pdf"


@pytest.fixture
def store():
    s = rag_fakes.install()
    yield s
    rag_fakes.uninstall()


@pytest.fixture
def sync_db():
    s = get_settings()
    client = MongoClient(s.mongo_uri, tz_aware=True)
    yield client[s.mongo_db]
    client.close()


def test_sample_sop_chunks_keep_page_and_section():
    pages = extract_pages(SOP)
    assert len(pages) == 3
    chunks = chunk_pages("d1", "SOP", pages)
    assert len({c.id for c in chunks}) == len(chunks)
    assert all(len(c.text) <= CHUNK_CHARS * 1.5 for c in chunks)
    escalation = next(c for c in chunks if "more than 10 helmet violations" in c.text)
    assert escalation.meta["page"] == 2
    assert escalation.meta["section"].startswith("3. Head protection")
    assert all(c.meta["kind"] == "document" and c.meta["doc_id"] == "d1" for c in chunks)


def test_markdown_headings_and_long_paragraphs():
    long_para = " ".join(["word"] * 600)
    chunks = chunk_pages("d2", "Guide", ["# Intro\n\nShort intro.\n\n## Ladders\n\n" + long_para])
    assert chunks[0].meta["section"] == "Intro"
    assert {c.meta["section"] for c in chunks[1:]} == {"Ladders"}
    assert all(len(c.text) <= CHUNK_CHARS * 1.5 for c in chunks)
    assert chunk_pages("d3", "Empty", ["", "   "]) == []


def test_text_files_are_one_page(tmp_path):
    p = tmp_path / "note.md"
    p.write_text("# Note\n\nHello", encoding="utf-8")
    assert extract_pages(p) == ["# Note\n\nHello"]


def test_incident_chunk_is_a_readable_summary():
    oid = ObjectId()
    c = incident_chunk(
        {
            "_id": oid,
            "title": "No helmet",
            "violation": "no_helmet",
            "severity": "high",
            "risk_score": 72,
            "status": "false_positive",
            "camera_name": "Loading bay",
            "zone_name": "Dock apron",
            "detected_at": datetime(2026, 12, 1, 9, 30, tzinfo=UTC),
            "confidence": 0.81,
            "rule_trace": ["Demo data: x", "6 of 10 frames"],
            "history": [{"note": "Helmet was on, camera missed it"}],
            "demo": True,
        }
    )
    assert c.id == f"inc:{oid}"
    assert "status false positive" in c.text and "zone Dock apron" in c.text and "81%" in c.text
    assert "6 of 10 frames" in c.text and "Demo data" not in c.text.split("Why it fired")[1].split("\n")[0]
    assert "camera missed it" in c.text and "generated demo data" in c.text
    assert c.meta["zone"] == "Dock apron" and c.meta["demo"] is True and c.meta["detected_ts"] > 0


def test_rrf_scores_and_ranks():
    a, b, c = ("a", "A", {}), ("b", "B", {}), ("c", "C", {})
    fused = rrf({"bm25": [a, b], "dense": [b, c]})
    assert [h.id for h in fused] == ["b", "a", "c"]
    assert fused[0].score == pytest.approx(1 / (RRF_K + 2) + 1 / (RRF_K + 1))
    assert fused[0].ranks == {"bm25": 2, "dense": 1}


def _seed_store(store):
    from app.rag.models import get_models
    from app.rag.text import Chunk

    chunks = [
        Chunk("doc:x:0", "Safety helmets must be worn at all times on the dock apron.", {"kind": "document", "doc_id": "x"}),
        Chunk("doc:x:1", "Forklift lane is restricted to authorised operators.", {"kind": "document", "doc_id": "x"}),
        Chunk("doc:x:2", "Dust masks are required while picking in the aisles.", {"kind": "document", "doc_id": "x"}),
        Chunk("inc:1", "Incident: No helmet on the dock apron, severity high.", {"kind": "incident", "incident_id": "1"}),
    ]
    embedder, _ = get_models()
    store.upsert(chunks, embedder.embed_documents([c.text for c in chunks]))


@pytest.mark.parametrize("mode", ["dense", "hybrid", "hybrid_rerank"])
def test_retrieval_modes_find_the_helmet_rule(store, mode):
    _seed_store(store)
    hits = retrieve("helmet rule on the dock apron", k=2, mode=mode, store=store)
    assert hits and {h.id for h in hits} & {"doc:x:0", "inc:1"}
    if mode == "hybrid_rerank":
        assert "fused" in hits[0].ranks


def test_kind_filter_and_empty_store(store):
    assert retrieve("anything", store=store) == []
    assert store.keyword("anything", 5) == []
    _seed_store(store)
    hits = retrieve("helmet dock apron", k=5, kind="document", store=store)
    assert hits and all(h.meta["kind"] == "document" for h in hits)
    assert store.count() == 4 and store.count({"kind": "incident"}) == 1
    store.delete_where({"doc_id": "x"})
    assert store.count() == 1


def test_index_document_and_failures(store, sync_db, tmp_path):
    from app.services.storage import path_for

    key = "documents/test-sop.pdf"
    path_for(key).parent.mkdir(parents=True, exist_ok=True)
    path_for(key).write_bytes(SOP.read_bytes())
    oid = sync_db.documents.insert_one({"title": "SOP", "file_key": key, "status": "queued"}).inserted_id
    n = indexing.index_document(sync_db, str(oid), store)
    doc = sync_db.documents.find_one({"_id": oid})
    assert n > 0 and doc["status"] == "ready" and doc["chunks"] == n and doc["pages"] == 3
    assert store.count({"doc_id": str(oid)}) == n
    # Re-indexing replaces, not duplicates.
    assert indexing.index_document(sync_db, str(oid), store) == n and store.count({"doc_id": str(oid)}) == n
    indexing.remove_document(str(oid), store)
    assert store.count({"doc_id": str(oid)}) == 0
    # An empty text file fails with a readable error.
    empty = "documents/blank.txt"
    path_for(empty).write_text("   ", encoding="utf-8")
    bad = sync_db.documents.insert_one({"title": "Blank", "file_key": empty, "status": "queued"}).inserted_id
    assert indexing.index_document(sync_db, str(bad), store) == 0
    assert "No text found" in sync_db.documents.find_one({"_id": bad})["error"]
    assert indexing.index_document(sync_db, str(ObjectId()), store) == 0


def test_index_incidents_picks_up_new_and_changed(store, sync_db):
    now = datetime.now(UTC)
    base = {"title": "No helmet", "violation": "no_helmet", "severity": "high", "status": "open", "camera_name": "Cam"}
    ids = sync_db.incidents.insert_many(
        [{**base, "detected_at": now - timedelta(minutes=i), "updated_at": now - timedelta(minutes=i)} for i in range(3)]
    ).inserted_ids
    assert indexing.index_incidents(sync_db, store) == 3
    assert indexing.index_incidents(sync_db, store) == 0
    sync_db.incidents.update_one(
        {"_id": ids[0]}, {"$set": {"status": "resolved", "updated_at": datetime.now(UTC) + timedelta(seconds=1)}}
    )
    assert indexing.index_incidents(sync_db, store) == 1
    assert store.count({"kind": "incident"}) == 3


def test_default_store_is_embedded_under_storage_dir():
    from app.rag.store import get_store, set_store
    from app.services.storage import root

    set_store(None)
    try:
        s = get_store()
        assert get_store() is s and s.count() >= 0
        assert (root() / "chroma").is_dir()
    finally:
        set_store(None)
