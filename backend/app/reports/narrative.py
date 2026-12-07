"""Report narrative: the LLM writes prose around numbers it is given; a validator checks every number.

The validator extracts each number written in the narrative and checks it against the set of
numbers the facts allow (each fact value, its usual roundings, percentages of ratios, minutes and
hours of durations, and the numbers inside dates and labels). Any other number is a mismatch.
On a mismatch the LLM gets one retry with the offending numbers listed; if it still fails, the
report uses a fixed template written from the facts, which passes by construction.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

from app.core.logging import get_logger
from app.rag.llm import LLM, LLMError
from app.services.analytics_service import SEVERITIES

log = get_logger(__name__)

NUMBER_RE = re.compile(r"(?<![\w.])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")

PROMPT = """You write the narrative for a workplace-safety incident report.

Use ONLY the numbers in the FACTS JSON below. Do not compute new numbers (no sums, differences,
averages or percentages of your own) and do not write any number that is not in the facts.
Percentages are given as ratios (0.861 means 86.1%); durations ending in _s are seconds and may be
written in minutes. Avoid numbered lists. If something is not in the facts, leave it out.

Return JSON only:
{"summary": "2-4 sentences", "highlights": ["3-5 short points"], "recommendations": ["2-4 concrete actions"]}

FACTS:
"""


def _add_variants(v: float, out: set[float], key: str = "") -> None:
    out.add(round(v, 6))
    for d in (0, 1, 2):
        out.add(round(v, d))
    if 0 <= v <= 1 and not key.endswith("_n"):
        for d in (0, 1, 2):
            out.add(round(v * 100, d))
    if key.endswith("_s"):
        for d in (0, 1):
            out.add(round(v / 60, d))
            out.add(round(v / 3600, d))


def allowed_numbers(facts: Any, extra_text: str = "") -> set[float]:
    out: set[float] = {0.0}  # "00" in clock times

    def walk(x: Any, key: str = "") -> None:
        if isinstance(x, bool) or x is None:
            return
        if isinstance(x, (int, float)):
            _add_variants(float(x), out, key)
        elif isinstance(x, str):
            for m in NUMBER_RE.finditer(x):
                _add_variants(float(m.group().replace(",", "")), out)
        elif isinstance(x, dict):
            for k, v in x.items():
                walk(v, str(k))
        elif isinstance(x, list):
            for v in x:
                walk(v, key)

    walk(facts)
    walk(extra_text)
    return out


def find_mismatches(text: str, allowed: set[float]) -> list[str]:
    bad = []
    for m in NUMBER_RE.finditer(text):
        v = float(m.group().replace(",", ""))
        if not any(abs(v - a) < 1e-9 for a in allowed):
            bad.append(m.group())
    return bad


def narrative_text(n: dict[str, Any]) -> str:
    return "\n".join([n.get("summary", ""), *n.get("highlights", []), *n.get("recommendations", [])])


def _parse(content: str) -> dict[str, Any]:
    m = re.search(r"\{.*\}", content or "", re.S)
    if not m:
        raise ValueError("no JSON object in the answer")
    data = json.loads(m.group())
    return {
        "summary": str(data.get("summary", "")).strip(),
        "highlights": [str(x).strip() for x in data.get("highlights", []) if str(x).strip()][:6],
        "recommendations": [str(x).strip() for x in data.get("recommendations", []) if str(x).strip()][:5],
    }


def _pct(v: float | None) -> str:
    return f"{v * 100:.1f}%" if v is not None else "not measured"


def template_narrative(facts: dict[str, Any], period_label: str) -> dict[str, Any]:
    """Deterministic narrative built only from the facts (the fallback; always validates)."""
    k = facts["kpis"]
    sev = k["by_severity"]
    summary = (
        f"{period_label}: {k['incidents']} incidents were recorded, {k['severe']} of them high or critical. "
        f"PPE compliance was {_pct(k['compliance'])}."
    )
    highlights = ["Severity: " + ", ".join(f"{sev[s]} {s}" for s in SEVERITIES) + "."]
    if facts.get("top_zone"):
        highlights.append(f"Most incidents were in {facts['top_zone']['zone']} ({facts['top_zone']['incidents']}).")
    if facts["violations"]:
        v = facts["violations"][0]
        highlights.append(f"The most common violation was {v['label'].lower()} ({v['incidents']}).")
    if k["mtta_s"] is not None:
        highlights.append(f"Incidents were acknowledged in {round(k['mtta_s'] / 60, 1)} minutes on average.")
    recs = []
    if facts.get("top_zone"):
        recs.append(f"Increase supervision and PPE checks in {facts['top_zone']['zone']}.")
    if facts.get("peak_hour") is not None:
        recs.append(f"Brief crews before the busiest hour ({facts['peak_hour']:02d}:00).")
    recs.append("Review open incidents and false positives with the camera owners.")
    return {"summary": summary, "highlights": highlights, "recommendations": recs}


async def write_narrative(
    llm: LLM | None,
    facts: dict[str, Any],
    period_label: str,
    prompt: str = PROMPT,
    template: Callable[[dict[str, Any], str], dict[str, Any]] = template_narrative,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Returns (narrative, validation record). `prompt` and `template` let other summaries reuse the checks."""
    allowed = allowed_numbers(facts, period_label)
    attempts: list[dict[str, Any]] = []
    if llm is not None:
        messages: list[dict[str, Any]] = [
            {"role": "user", "content": prompt + json.dumps({"period": period_label, **facts}, default=str)}
        ]
        for _ in range(2):
            try:
                msg = await llm.chat(messages)
                narrative = _parse(msg.get("content") or "")
            except (LLMError, ValueError, json.JSONDecodeError) as exc:
                attempts.append({"error": str(exc)[:200]})
                break
            text = narrative_text(narrative)
            bad = find_mismatches(text, allowed)
            attempts.append({"numbers_checked": len(NUMBER_RE.findall(text)), "mismatches": bad})
            if not bad:
                return narrative, {
                    "source": "llm",
                    "model": getattr(llm, "model_used", llm.model),
                    "numbers_checked": len(NUMBER_RE.findall(text)),
                    "mismatches": [],
                    "attempts": attempts,
                }
            messages += [
                {"role": "assistant", "content": msg.get("content") or ""},
                {
                    "role": "user",
                    "content": (
                        f"These numbers are not in the facts: {', '.join(bad)}. Rewrite using only numbers from the facts."
                    ),
                },
            ]
    narrative = template(facts, period_label)
    text = narrative_text(narrative)
    bad = find_mismatches(text, allowed)
    if bad:  # would be a bug in the template; keep it visible rather than hide it
        log.error("template_narrative_mismatch", mismatches=bad)
    return narrative, {
        "source": "template",
        "model": None,
        "numbers_checked": len(NUMBER_RE.findall(text)),
        "mismatches": bad,
        "attempts": attempts,
    }
