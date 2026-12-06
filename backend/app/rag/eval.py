"""Retrieval evaluation: BM25 vs dense vs hybrid vs hybrid + reranker, on SOP passages mixed with incidents.

    python -m app.rag.eval                 # real models (downloads ~200 MB from Hugging Face once)
    python -m app.rag.eval --fake          # offline stand-in models, to check the script itself

Corpus: the sample SOP (backend/demo/knowledge/site-safety-sop.pdf) chunked exactly as uploads are, plus one
summary per incident for a generated demo week (the seed_demo_week generator, fixed seed; no database needed).
The incidents are both an answer source and, for SOP questions, hundreds of distractors.

Questions (QUESTIONS below) are hand-written. Each SOP question names a phrase that only the right passage
contains, so relevance does not depend on how the text was chunked. Many are paraphrases that share few words
with the passage ("Someone has collapsed" -> "person-down alert"), some use exact codes ("IS 2925"). Each incident
question names the incidents that answer it by their metadata (violation, zone, camera) or their text.

Metrics per mode: Hit@1, Hit@3, Hit@5 (a relevant passage in the top k), MRR@10, and for incident questions
Precision@5 (how many of the top 5 are relevant). Retrieval latency is the median per question.

Writes research/metrics/rag/{results.json,RESULTS.md}.
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from bson import ObjectId

from app.rag.models import get_models, reset_models, set_models
from app.rag.retriever import Hit, retrieve
from app.rag.store import COLLECTION, KnowledgeStore
from app.rag.text import Chunk, chunk_pages, extract_pages, incident_chunk

ROOT = Path(__file__).resolve().parents[3]
SOP = ROOT / "backend" / "demo" / "knowledge" / "site-safety-sop.pdf"
MODES = ("bm25", "dense", "hybrid", "hybrid_rerank")
K = 10


@dataclass
class Question:
    q: str
    kind: str  # "sop" or "incident"
    style: str  # "paraphrase", "keyword" or "lookup"
    relevant: Callable[[str, dict[str, Any]], bool]
    batch: str = "v1"  # "v1" = written while building the copilot; "v2" = held out, written after it was frozen


def phrase(p: str) -> Callable[[str, dict[str, Any]], bool]:
    p = p.lower()
    return lambda text, meta: meta.get("kind") != "incident" and p in " ".join(text.lower().split())


def incidents(violation: str | None = None, zone: str | None = None, text: str | None = None, title: str | None = None):
    def ok(t: str, m: dict[str, Any]) -> bool:
        return (
            m.get("kind") == "incident"
            and (violation is None or m.get("violation") == violation)
            and (zone is None or m.get("zone") == zone)
            and (text is None or text.lower() in t.lower())
            and (title is None or title.lower() in str(m.get("title", "")).lower())
        )

    return ok


def sop(q: str, answer_phrase: str, style: str = "paraphrase", batch: str = "v1") -> Question:
    return Question(q, "sop", style, phrase(answer_phrase), batch)


def inc(q: str, *args: str | None, batch: str = "v1", **kwargs: str | None) -> Question:
    return Question(q, "incident", "lookup", incidents(*args, **kwargs), batch)


def sop2(q: str, answer_phrase: str, style: str = "paraphrase") -> Question:
    return sop(q, answer_phrase, style, batch="v2")


def inc2(q: str, *args: str | None, **kwargs: str | None) -> Question:
    return inc(q, *args, batch="v2", **kwargs)


QUESTIONS: list[Question] = [
    sop("What does the SOP say to do when a zone has too many helmet violations?", "more than 10 helmet violations"),
    sop("Which standard must our safety helmets meet?", "EN 397"),
    sop("Does IS 2925 apply here?", "IS 2925", "keyword"),
    sop("How often do hard hats have to be replaced?", "every 3 years"),
    sop("Is it OK to carry a helmet in your hand instead of wearing it?", "carried in the hand"),
    sop("What happens the third time someone is caught without head protection?", "removal from site"),
    sop("Which class of hi-vis vest is required?", "Class 2"),
    sop("EN ISO 20471", "EN ISO 20471", "keyword"),
    sop("Can a worker wear a jacket over the vest?", "not covered by other clothing"),
    sop("How are vest violations dealt with?", "same way as helmet violations"),
    sop("When do pickers need a respirator?", "FFP2"),
    sop("Can a dust mask be reused the next day?", "single use"),
    sop("Who is allowed in the forklift lane?", "forklift operators may enter"),
    sop("A pedestrian walked into the forklift lane. What should the supervisor do?", "clear the lane immediately"),
    sop("Who decides whether barriers or signage need to change?", "barriers or signage"),
    sop("Someone has collapsed on the warehouse floor. What do we do?", "medical emergency"),
    sop("Should we move an injured worker?", "do not move the person"),
    sop("How quickly must a critical alert be acknowledged?", "within 5 minutes"),
    sop("What is the response time for a low-severity alert?", "medium and low alerts"),
    sop("The camera flagged a worker who was actually wearing a helmet. What should I do?", "false positive with a short note"),
    sop("When is the weekly safety report reviewed?", "every Monday"),
    sop("What happens to a zone whose compliance is below 85%?", "action owner", "keyword"),
    sop("How long do we keep incident records?", "12 months"),
    sop("Does the AI system replace supervisors?", "does not replace supervision"),
    sop("SV-SOP-001 revision", "SV-SOP-001", "keyword"),
    sop("Why are masks needed in the picking aisle?", "pallet dust"),
    inc("Show helmet violations on the dock apron", "no_helmet", "Dock apron"),
    inc("Missing dust masks in the picking aisle", "no_mask", "Picking aisle"),
    inc("Has anyone entered the forklift lane?", "restricted_zone"),
    inc("Were there any falls or person-down alerts?", "fall"),
    inc("Which alerts were false alarms caused by a shadow or partial view?", text="Shadow / partial view"),
    inc("Vest violations in the warehouse aisle", "no_vest", "Picking aisle"),
    inc("Incidents where the worker was briefed and given the missing gear", text="Worker briefed"),
    inc("Critical incidents at the loading bay", text="severity critical", title="Loading bay"),
    # v2: held-out questions, written after the retriever and its settings were frozen (Phase 8), so they could not
    # have shaped any design choice. Most are worded to share few words with the passage that answers them.
    sop2("Do contractors and visitors have to follow these rules too?", "employees, contractors and visitors"),
    sop2("Which parts of the site does this procedure cover?", "the main gate, the loading bay"),
    sop2("Who makes sure people follow the rules during a shift?", "supervisors enforce it on their shift"),
    sop2("Who is responsible for this document?", "owner: site safety manager"),
    sop2("Do forklift drivers need a hard hat in their lane?", "except the forklift lane"),
    sop2("Do hard hats need checking before work starts?", "inspected before each shift"),
    sop2("My hard hat took a knock from falling material. Can I keep using it?", "replaced after any impact"),
    sop2("Does it count if I wear my hard hat back to front?", "worn backwards"),
    sop2("Is an undone chin strap a problem?", "chin strap loose"),
    sop2("What happens the first time a worker is caught without head protection?", "records a verbal warning"),
    sop2("A worker was caught twice this week without a hard hat. What now?", "written warning"),
    sop2("How long should the briefing be when a zone keeps breaking the helmet rule?", "10-minute toolbox talk"),
    sop2("Where should we keep extra hard hats?", "stocked at the zone entrance"),
    sop2("My hi-vis is filthy and the colour has gone. What should I do?", "dirty or faded vests are replaced"),
    sop2("Can I leave my reflective vest open?", "vests must be fastened"),
    sop2("Do people at the entrance yard need hi-vis?", "vests are required in the main gate yard"),
    sop2("Do I need face protection while shrink-wrapping loads?", "wrapping or breaking down pallets"),
    sop2("My face covering got soaked. Can I keep it on?", "damaged or wet"),
    sop2("What filter rating should the dust masks have?", "ffp2 dust masks"),
    sop2("How serious is it when a pedestrian walks into the truck lane?", "high-severity incident"),
    sop2("Should trucks keep driving while someone is in their lane?", "stop forklift movement"),
    sop2("How long do we have to log a lane intrusion?", "record the incident within 30 minutes"),
    sop2("Who looks at repeated intrusions into the same area?", "reviewed by the site safety manager"),
    sop2("A worker fell off a ladder. Who should go to them first?", "nearest first-aider"),
    sop2("Who should the supervisor phone after a fall?", "site emergency number"),
    sop2("Can we carry a fallen worker out of the way?", "unless they are in further danger"),
    sop2("By when must a high-severity alert be closed or passed up the chain?", "resolved or escalated within 30 minutes"),
    sop2("How fast must a medium alert be picked up?", "acknowledged within 30 minutes during the shift"),
    sop2("What happens to the notes we add to wrong alerts?", "used to retrain the detection model"),
    sop2("Which zones get an owner and a deadline after the weekly review?", "compliance below 85%"),
    sop2("Where do the weekly reports end up?", "filed with the site safety minutes"),
    sop2("Is this an actual site procedure?", "it is not a real procedure"),
    sop2("EN 397", "en 397", "keyword"),
    sop2("FFP2", "ffp2", "keyword"),
    sop2("toolbox talk", "toolbox talk", "keyword"),
    sop2("first-aider", "first-aider", "keyword"),
    sop2("verbal warning", "verbal warning", "keyword"),
    sop2("Dock 2", "dock 2", "keyword"),
    inc2("Who went into the truck lane at the loading bay?", "restricted_zone", "Forklift lane"),
    inc2("No hard hat in the warehouse aisle", "no_helmet", "Picking aisle"),
    inc2("Hi-vis missing on the dock apron", "no_vest", "Dock apron"),
    inc2("False alarms in the picking aisle", zone="Picking aisle", text="Shadow / partial view"),
    inc2("Has anyone been reported lying on the floor?", "fall"),
    inc2("Pickers working without a respirator", "no_mask"),
    inc2("Helmet incidents that have been resolved", "no_helmet", text="status resolved"),
    inc2("Which incidents are still open?", text="status open"),
    inc2("High-risk incidents in the forklift lane", zone="Forklift lane", text="severity high"),
    inc2("Vest problems that turned out to be false positives", "no_vest", text="status false positive"),
]


def demo_incidents(seed: int = 7) -> list[dict[str, Any]]:
    """A fixed demo week from the seed generator, built in memory (no database)."""
    from app.scripts.seed_demo_week import EXTRA_CAMERAS, DemoZone, generate

    zones = []
    for spec in EXTRA_CAMERAS:
        cam_id = ObjectId()
        for name, ztype, crit, req, comp in spec["zones"]:
            zones.append(
                DemoZone(ObjectId(), name, str(ztype.value), crit, [str(r.value) for r in req], comp, cam_id, spec["name"])
            )
    until = datetime(2026, 12, 7, tzinfo=UTC)
    officer = {"_id": ObjectId(), "name": "Demo officer"}
    items, _ = generate(zones, until - timedelta(days=7), until, "Asia/Kolkata", officer, seed=seed)
    return items


def build_corpus(seed: int = 7) -> list[Chunk]:
    chunks = chunk_pages("sop", "Site PPE and Zone Safety SOP", extract_pages(SOP))
    return chunks + [incident_chunk(d) for d in demo_incidents(seed)]


def bm25(query: str, store: KnowledgeStore, k: int) -> list[Hit]:
    return [Hit(i, t, m, 0.0) for i, t, m in store.keyword(query, k)]


def evaluate(store: KnowledgeStore, corpus: list[Chunk], questions: list[Question] = QUESTIONS) -> dict[str, Any]:
    texts = {c.id: (c.text, c.meta) for c in corpus}
    for q in questions:
        if not any(q.relevant(t, m) for t, m in texts.values()):
            raise ValueError(f"No passage in the corpus answers: {q.q!r}. Fix the question or its relevance rule.")
    out: dict[str, Any] = {}
    for mode in MODES:
        per_q = []
        times = []
        for q in questions:
            t0 = time.perf_counter()
            hits = bm25(q.q, store, K) if mode == "bm25" else retrieve(q.q, k=K, mode=mode, store=store)
            times.append((time.perf_counter() - t0) * 1000)
            rel = [q.relevant(h.text, h.meta) for h in hits]
            first = next((i for i, r in enumerate(rel) if r), None)
            per_q.append(
                {
                    "q": q.q,
                    "kind": q.kind,
                    "style": q.style,
                    "batch": q.batch,
                    "first_relevant_rank": None if first is None else first + 1,
                    "p_at_5": sum(rel[:5]) / 5,
                }
            )
        out[mode] = {"questions": per_q, "median_ms": round(statistics.median(times), 1), **summarise(per_q)}
    return out


def summarise(per_q: list[dict[str, Any]]) -> dict[str, Any]:
    def block(rows: list[dict[str, Any]]) -> dict[str, float]:
        n = len(rows) or 1
        rank = [r["first_relevant_rank"] for r in rows]
        return {
            "n": len(rows),
            "hit@1": round(sum(1 for x in rank if x and x <= 1) / n, 3),
            "hit@3": round(sum(1 for x in rank if x and x <= 3) / n, 3),
            "hit@5": round(sum(1 for x in rank if x and x <= 5) / n, 3),
            "mrr@10": round(sum(1 / x for x in rank if x) / n, 3),
            "p@5": round(sum(r["p_at_5"] for r in rows) / n, 3),
        }

    return {
        "all": block(per_q),
        "sop": block([r for r in per_q if r["kind"] == "sop"]),
        "sop_paraphrase": block([r for r in per_q if r["kind"] == "sop" and r["style"] == "paraphrase"]),
        "sop_keyword": block([r for r in per_q if r["kind"] == "sop" and r["style"] == "keyword"]),
        "incident": block([r for r in per_q if r["kind"] == "incident"]),
        "v1": block([r for r in per_q if r.get("batch", "v1") == "v1"]),
        "v2_held_out": block([r for r in per_q if r.get("batch") == "v2"]),
    }


LABELS = {
    "bm25": "BM25 only",
    "dense": "Dense vectors",
    "hybrid": "Hybrid (BM25 + dense, RRF)",
    "hybrid_rerank": "Hybrid + reranker (default)",
}


def table(results: dict[str, Any], corpus: list[Chunk], models: str) -> str:
    sop_n = sum(1 for c in corpus if c.meta.get("kind") != "incident")
    first = results[MODES[0]]
    lines = [
        "# Retrieval evaluation (Safety Copilot)",
        "",
        f"Corpus: {sop_n} SOP passages + {len(corpus) - sop_n} incident summaries (one generated demo week). "
        f"{first['all']['n']} hand-written questions: {first['sop']['n']} about the SOP "
        f"({first['sop_paraphrase']['n']} paraphrased, {first['sop_keyword']['n']} exact terms), "
        f"{first['incident']['n']} about incidents; {first['v2_held_out']['n']} of them held out (written after the "
        f"retriever was frozen). Models: {models}.",
        "",
        "| Mode | Hit@1 | Hit@3 | Hit@5 | MRR@10 | SOP paraphrase MRR | SOP exact-term MRR | Incident P@5 "
        "| MRR v1 | MRR held-out | Median ms |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for m in MODES:
        r = results[m]
        lines.append(
            f"| {LABELS[m]} | {r['all']['hit@1']:.3f} | {r['all']['hit@3']:.3f} | {r['all']['hit@5']:.3f} | "
            f"{r['all']['mrr@10']:.3f} | {r['sop_paraphrase']['mrr@10']:.3f} | {r['sop_keyword']['mrr@10']:.3f} | "
            f"{r['incident']['p@5']:.3f} | {r['v1']['mrr@10']:.3f} | {r['v2_held_out']['mrr@10']:.3f} | "
            f"{r['median_ms']} |"
        )
    lines += [
        "",
        "Hit@k: share of questions with a relevant passage in the top k. MRR@10: mean of 1 / rank of the first "
        "relevant passage. Incident P@5: share of the top 5 that are relevant incidents. Latency is retrieval only "
        "(no LLM), on the machine named in results.json.",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fake", action="store_true", help="offline stand-in models (checks the script, not the models)")
    ap.add_argument("--out", type=Path, default=ROOT / "research" / "metrics" / "rag")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args(argv)

    import contextlib

    import chromadb
    from chromadb.config import Settings

    if args.fake:
        from app.rag.models import HashingEmbedder, OverlapReranker

        set_models(HashingEmbedder(), OverlapReranker())
        models = "offline stand-ins (hashing embedder, word-overlap reranker): NOT the production models"
    else:
        import os

        from app.core.config import Settings as AppSettings
        from app.rag.models import FastEmbedEmbedder, FastEmbedReranker

        # The production defaults, overridable like the app's own settings (no JWT secret etc. needed here).
        embed = os.environ.get("EMBED_MODEL", AppSettings.model_fields["embed_model"].default)
        rerank = os.environ.get("RERANK_MODEL", AppSettings.model_fields["rerank_model"].default)
        set_models(FastEmbedEmbedder(embed), FastEmbedReranker(rerank))
        models = f"{embed} embeddings, {rerank} reranker"
    try:
        client = chromadb.EphemeralClient(settings=Settings(anonymized_telemetry=False, allow_reset=True))
        with contextlib.suppress(Exception):
            client.delete_collection(COLLECTION)
        store = KnowledgeStore(client)
        corpus = build_corpus(args.seed)
        embedder, _ = get_models()
        store.upsert(corpus, embedder.embed_documents([c.text for c in corpus]))
        results = evaluate(store, corpus)
    finally:
        reset_models()
    md = table(results, corpus, models)
    args.out.mkdir(parents=True, exist_ok=True)
    meta = {"models": models, "corpus": len(corpus), "python": platform.python_version(), "machine": platform.machine()}
    (args.out / "results.json").write_text(json.dumps({**meta, "results": results}, indent=2) + "\n")
    (args.out / "RESULTS.md").write_text(md + "\n")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
