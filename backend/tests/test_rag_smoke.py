"""Real-model smoke test (runs in CI with RAG_SMOKE=1; needs to download about 200 MB from Hugging Face).

Indexes the sample SOP with the production embedder and reranker and checks that the demo
question retrieves the helmet-escalation clause (section 3.5) near the top in every mode.
"""

import os
from pathlib import Path

import pytest

from app.rag.models import FastEmbedEmbedder, FastEmbedReranker, reset_models, set_models
from app.rag.retriever import retrieve
from app.rag.text import chunk_pages, extract_pages
from tests.rag_fakes import fresh_store

pytestmark = pytest.mark.skipif(not os.environ.get("RAG_SMOKE"), reason="set RAG_SMOKE=1 to download and run the real models")
SOP = Path(__file__).resolve().parents[1] / "demo" / "knowledge" / "site-safety-sop.pdf"


@pytest.mark.parametrize("mode", ["dense", "hybrid", "hybrid_rerank"])
def test_real_models_find_the_helmet_escalation_clause(mode):
    embedder = FastEmbedEmbedder("BAAI/bge-small-en-v1.5")
    reranker = FastEmbedReranker("Xenova/ms-marco-MiniLM-L-12-v2")
    set_models(embedder, reranker)
    try:
        store = fresh_store()
        chunks = chunk_pages("sop", "SOP", extract_pages(SOP))
        store.upsert(chunks, embedder.embed_documents([c.text for c in chunks]))
        hits = retrieve("What does the SOP say to do when a zone has too many helmet violations?", k=3, mode=mode, store=store)
        assert any("more than 10 helmet violations" in h.text for h in hits), [h.text[:80] for h in hits]
        assert len(embedder.embed_query("helmet")) == 384
    finally:
        reset_models()
