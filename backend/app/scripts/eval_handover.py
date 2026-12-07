"""How much does the number validator protect a shift handover note? A mutation test.

    python -m app.scripts.eval_handover          (needs MongoDB at MONGO_URI; uses a throwaway database)

Method:
  A week of synthetic incidents (the demo-week generator, seed 11, 3 zones on 2 cameras) is written to a
  throwaway database. For each of the 21 eight-hour shifts the handover facts are built and the template note
  is written; it passes the validator by construction. Then every number written in the note is corrupted,
  one at a time, in four ways that an LLM might get a number wrong:

    off_by_one   the number plus one (a miscount)
    magnitude    the number times ten (a dropped or extra digit)
    invented     a number from 1 to 999 that appears nowhere in the facts (a made-up figure)
    swapped      another number that does appear in the facts (right number, wrong place)

  A corruption is caught if the validator reports a mismatch. Detection rates are bootstrapped by shift.
  The note is template text, not LLM text, so this measures the validator's coverage, not an LLM's error
  rate. Real LLM faithfulness needs GROQ_API_KEY (backend/app/rag/eval.py measures it for the Copilot).

Writes research/metrics/handover/{results.json,RESULTS.md}.
"""

from __future__ import annotations

import asyncio
import json
import random
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from bson import ObjectId
from pymongo import AsyncMongoClient

from app.core.config import get_settings
from app.reports.handover import build_handover_facts, narrative_facts, shift_label, template_handover
from app.reports.narrative import NUMBER_RE, allowed_numbers, find_mismatches, narrative_text
from app.scripts.seed_demo_week import DemoZone, generate

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "ml" / "eval"))
from stats import bootstrap_ci  # noqa: E402

TZ = "Asia/Kolkata"
SHIFT_H = 8
KINDS = ("off_by_one", "magnitude", "invented", "swapped")


def _fmt(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else f"{v:g}"


def mutants(text: str, allowed: set[float], rng: random.Random) -> list[tuple[str, str]]:
    """(kind, corrupted text) for every number in `text`."""
    out = []
    pool = sorted(a for a in allowed if a >= 1 and float(a).is_integer())
    invented = [x for x in range(1, 1000) if not any(abs(x - a) < 1e-9 for a in allowed)]
    for m in NUMBER_RE.finditer(text):
        v = float(m.group().replace(",", ""))

        def put(new: float, a: int = m.start(), b: int = m.end()) -> str:
            return text[:a] + _fmt(new) + text[b:]

        out.append(("off_by_one", put(v + 1)))
        out.append(("magnitude", put(v * 10 if v else 10)))
        out.append(("invented", put(rng.choice(invented))))
        others = [a for a in pool if abs(a - v) > 1e-9]
        if others:
            out.append(("swapped", put(rng.choice(others))))
    return out


async def main() -> None:
    s = get_settings()
    client: AsyncMongoClient = AsyncMongoClient(s.mongo_uri, tz_aware=True)
    db = client[f"safevision_eval_{uuid.uuid4().hex[:8]}"]
    try:
        cam_a, cam_b = ObjectId(), ObjectId()
        zones = [
            DemoZone(ObjectId(), "Dock apron", "ppe_required", 4, ["helmet", "vest"], 0.84, cam_a, "Loading bay"),
            DemoZone(ObjectId(), "Forklift lane", "restricted", 5, [], None, cam_a, "Loading bay"),
            DemoZone(ObjectId(), "Picking aisle", "ppe_required", 2, ["helmet", "vest", "mask"], 0.91, cam_b, "Aisle"),
        ]
        start = datetime(2026, 11, 23, 0, 30, tzinfo=UTC)  # Mon 23 Nov 06:00 IST
        end = start + timedelta(days=7)
        officer = {"_id": ObjectId(), "name": "Eval Officer"}
        incidents, _ = generate(zones, start - timedelta(days=2), end, TZ, officer, seed=11)
        await db.incidents.insert_many(incidents)

        rng = random.Random(2026)
        per_shift = []
        t = start
        while t < end:
            u = t + timedelta(hours=SHIFT_H)
            facts = narrative_facts(await build_handover_facts(db, t, u, TZ))
            label = shift_label(t, u, TZ)
            text = narrative_text(template_handover(facts, label))
            allowed = allowed_numbers(facts, label)
            clean_bad = find_mismatches(text, allowed)
            row = {
                "shift": label,
                "incidents": facts["incidents"],
                "numbers": len(NUMBER_RE.findall(text)),
                "clean_mismatches": clean_bad,
            }
            for kind in KINDS:
                row[kind] = [0, 0]  # [mutants, caught]
            for kind, bad_text in mutants(text, allowed, rng):
                row[kind][0] += 1
                row[kind][1] += bool(find_mismatches(bad_text, allowed))
            per_shift.append(row)
            t = u
    finally:
        await client.drop_database(db.name)
        await client.close()

    def rate(kind: str):
        def f(rows: list[dict]) -> float | None:
            n = sum(r[kind][0] for r in rows)
            return sum(r[kind][1] for r in rows) / n if n else None

        return f

    results = {}
    for kind in KINDS:
        n = sum(r[kind][0] for r in per_shift)
        caught = sum(r[kind][1] for r in per_shift)
        lo, hi = bootstrap_ci(per_shift, rate(kind))
        results[kind] = {"mutants": n, "caught": caught, "rate": round(caught / n, 3), "ci95": [round(lo, 3), round(hi, 3)]}
    numbers = sum(r["numbers"] for r in per_shift)
    false_alarms = sum(bool(r["clean_mismatches"]) for r in per_shift)
    labels = {
        "off_by_one": "Off by one (miscount)",
        "magnitude": "Times ten (digit slip)",
        "invented": "Invented number",
        "swapped": "Real number, wrong place",
    }
    rows = [
        f"| {labels[k]} | {r['mutants']} | {r['caught']} | {r['rate']:.3f} [{r['ci95'][0]:.2f}, {r['ci95'][1]:.2f}] |"
        for k, r in results.items()
    ]
    md = "\n".join(
        [
            "# Shift handover: number validator mutation test",
            "",
            f"{len(per_shift)} eight-hour shifts of synthetic demo incidents "
            f"({sum(r['incidents'] for r in per_shift)} incidents). "
            f"The template notes contain {numbers} numbers; the validator flagged {false_alarms} of the "
            f"{len(per_shift)} clean notes (false alarms). Each number was then corrupted one at a time. "
            "95 % bootstrap intervals by shift.",
            "",
            "| Corruption | Mutants | Caught | Detection rate [95% CI] |",
            "| --- | --- | --- | --- |",
            *rows,
            "",
            "The validator checks that every number is one the facts allow; it does not check which fact a number is "
            "attached to. So invented numbers and digit slips are caught, miscounts are caught unless the wrong count "
            "happens to equal another fact (common with small counts), and a real number in the wrong place is never "
            "caught. The structured fields shown beside the note (counts, open-incident table) come straight from "
            "the database, so they do not depend on the note.",
            "",
        ]
    )
    out = ROOT / "research" / "metrics" / "handover"
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(
        json.dumps({"shifts": per_shift, "results": results, "false_alarms": false_alarms, "numbers": numbers}, indent=2) + "\n"
    )
    (out / "RESULTS.md").write_text(md)
    print(md)


if __name__ == "__main__":
    asyncio.run(main())
