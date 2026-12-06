"""The retrieval evaluation script runs end to end (offline models) and every question has an answer in the corpus."""

import json

from app.rag import eval as rag_eval


def test_every_question_has_a_relevant_passage():
    corpus = rag_eval.build_corpus()
    for q in rag_eval.QUESTIONS:
        assert any(q.relevant(c.text, c.meta) for c in corpus), q.q


def test_eval_writes_results_for_every_mode(tmp_path):
    assert rag_eval.main(["--fake", "--out", str(tmp_path)]) == 0
    data = json.loads((tmp_path / "results.json").read_text())
    assert set(data["results"]) == set(rag_eval.MODES)
    for mode in rag_eval.MODES:
        r = data["results"][mode]
        assert r["all"]["n"] == len(rag_eval.QUESTIONS)
        assert 0 <= r["all"]["mrr@10"] <= 1
    md = (tmp_path / "RESULTS.md").read_text()
    assert "NOT the production models" in md
    assert "Hybrid + reranker" in md
