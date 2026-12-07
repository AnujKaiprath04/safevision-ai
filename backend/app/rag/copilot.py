"""Safety Copilot: grounded answers with numbered citations.

1. Retrieve the most relevant SOP passages and incident summaries for the question (hybrid + rerank).
2. Give them to the LLM as numbered sources, plus one tool, `count_incidents`, that runs a real
   MongoDB aggregation. Counts therefore come from the database, never from the model's memory.
3. Each tool result also becomes a numbered source, so "[3]" can point at a database query.
4. Keep only citations that point at real sources; every source has a link that opens it.

Without an LLM key the Copilot still answers with the retrieved sources (retrieval-only mode).
"""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, time, timedelta
from typing import Any
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import get_settings
from app.core.logging import get_logger
from app.rag.llm import LLM, LLMError, get_llm
from app.rag.retriever import Hit, retrieve

log = get_logger(__name__)
MAX_TOOL_ROUNDS = 3
GROUP_FIELDS = {
    "zone": "$zone_name",
    "camera": "$camera_name",
    "violation": "$violation",
    "severity": "$severity",
    "status": "$status",
}

SYSTEM_PROMPT = """You are SafeVision Copilot, an assistant for industrial safety officers.

Rules:
- Answer ONLY from the numbered sources and tool results you are given. If they don't contain the answer, say so plainly.
- Cite every factual sentence with the source number in square brackets, e.g. [2]. Use only numbers that exist.
- For any count, ranking or "how many / which zone had the most" question, call count_incidents and cite its result.
  Never estimate counts from incident summaries.
- Quote SOP requirements faithfully; don't invent rules, regulation numbers or thresholds.
- Be brief: a direct answer first, then at most a few supporting sentences or bullets. No preamble.
- Incidents marked as demo data are generated examples; mention it if your answer relies on them."""

COUNT_TOOL = {
    "type": "function",
    "function": {
        "name": "count_incidents",
        "description": (
            "Count incidents in the SafeVision database, optionally grouped and filtered. "
            "Use for any question about how many, most, least, trends or comparisons."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "group_by": {"type": "string", "enum": ["none", "zone", "camera", "violation", "severity", "status", "day"]},
                "violation": {
                    "type": "string",
                    "enum": [
                        "no_helmet",
                        "no_vest",
                        "no_mask",
                        "no_goggle",
                        "no_gloves",
                        "no_boots",
                        "restricted_zone",
                        "fall",
                        "near_miss",
                    ],
                },
                "zone_name": {"type": "string", "description": "Exact zone name, e.g. 'Dock apron'"},
                "camera_name": {"type": "string"},
                "severity": {"type": "string", "enum": ["low", "medium", "high", "critical"]},
                "period": {
                    "type": "string",
                    "enum": ["today", "yesterday", "last_7_days", "last_week", "this_week", "last_30_days", "all_time"],
                    "description": "last_week = the previous Monday-Sunday; last_7_days = rolling",
                },
            },
            "required": ["group_by", "period"],
        },
    },
}


@dataclass
class Source:
    n: int
    kind: str  # document | incident | query
    title: str
    url: str
    snippet: str
    page: int | None = None
    data: dict[str, Any] | None = None


@dataclass
class Answer:
    text: str
    sources: list[Source]
    cited: list[int]
    mode: str  # llm | retrieval_only
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    model: str | None = None


def period_range(period: str, tz: str, now: datetime | None = None) -> tuple[datetime | None, datetime]:
    z = ZoneInfo(tz)
    now = (now or datetime.now(UTC)).astimezone(z)
    midnight = datetime.combine(now.date(), time(0), tzinfo=z)
    monday = midnight - timedelta(days=now.weekday())
    ranges = {
        "today": (midnight, now),
        "yesterday": (midnight - timedelta(days=1), midnight),
        "last_7_days": (now - timedelta(days=7), now),
        "this_week": (monday, now),
        "last_week": (monday - timedelta(days=7), monday),
        "last_30_days": (now - timedelta(days=30), now),
        "all_time": (None, now),
    }
    since, until = ranges.get(period, ranges["last_7_days"])
    return (since.astimezone(UTC) if since else None), until.astimezone(UTC)


async def count_incidents(db: AsyncDatabase, args: dict[str, Any], tz: str) -> dict[str, Any]:
    since, until = period_range(str(args.get("period", "last_7_days")), tz)
    match: dict[str, Any] = {"detected_at": {"$lt": until, **({"$gte": since} if since else {})}}
    for key, fld in (
        ("violation", "violation"),
        ("zone_name", "zone_name"),
        ("camera_name", "camera_name"),
        ("severity", "severity"),
    ):
        if args.get(key):
            match[fld] = str(args[key])[:80]
    group_by = str(args.get("group_by", "none"))
    if group_by == "day":
        key: Any = {"$dateToString": {"format": "%Y-%m-%d", "date": "$detected_at", "timezone": tz}}
    else:
        key = GROUP_FIELDS.get(group_by)
    pipeline: list[dict] = [{"$match": match}]
    if key is None:
        pipeline.append({"$count": "n"})
        rows = [r async for r in await db.incidents.aggregate(pipeline)]
        result: list[dict] = [{"group": "all", "count": rows[0]["n"] if rows else 0}]
    else:
        pipeline += [{"$group": {"_id": key, "count": {"$sum": 1}}}, {"$sort": {"count": -1, "_id": 1}}, {"$limit": 25}]
        result = [{"group": r["_id"] or "(none)", "count": r["count"]} async for r in await db.incidents.aggregate(pipeline)]
    demo = await db.incidents.count_documents({**match, "demo": True})
    return {
        "filters": {k: v for k, v in args.items() if v and k != "group_by"},
        "group_by": group_by,
        "from": since.isoformat() if since else None,
        "to": until.isoformat(),
        "time_zone": tz,
        "rows": result,
        "total": sum(r["count"] for r in result),
        "includes_demo_incidents": demo,
    }


def _hit_to_source(n: int, h: Hit) -> Source:
    m = h.meta
    if m.get("kind") == "incident":
        return Source(n, "incident", m.get("title", "Incident"), f"/incidents/{m['incident_id']}", h.text[:400])
    page = int(m.get("page") or 1)
    section = f" · {m['section']}" if m.get("section") else ""
    return Source(
        n,
        "document",
        f"{m.get('title', 'Document')}{section} (p. {page})",
        f"/api/v1/documents/{m['doc_id']}/file#page={page}",
        h.text[:600],
        page=page,
    )


QUERY_PARAMS = {"violation": "violation", "zone_name": "zone", "camera_name": "camera_name", "severity": "severity"}


def _query_source(n: int, args: dict[str, Any], result: dict[str, Any]) -> Source:
    """A count becomes a source whose link opens the Alerts list with the same filters and period."""
    rows = ", ".join(f"{r['group']}: {r['count']}" for r in result["rows"][:8]) or "no incidents"
    filters = ", ".join(f"{k.replace('_', ' ')} = {v}" for k, v in result["filters"].items())
    params = {"status": "all", "since": result["from"], "until": result["to"]}
    params |= {QUERY_PARAMS[k]: str(args[k]) for k in QUERY_PARAMS if args.get(k)}
    group = "" if result["group_by"] == "none" else f" by {result['group_by']}"
    return Source(
        n,
        "query",
        f"Incident count{group} ({filters})",
        "/incidents?" + urlencode({k: v for k, v in params.items() if v}),
        rows,
        data=result,
    )


def _sources_block(sources: list[Source]) -> str:
    parts = []
    for s in sources:
        label = {"document": "SOP/document", "incident": "Incident record", "query": "Database query"}[s.kind]
        parts.append(f"[{s.n}] {label}: {s.title}\n{s.snippet}")
    return "\n\n".join(parts)


CITE_RE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


def cited_numbers(text: str, valid: set[int]) -> list[int]:
    nums: list[int] = []
    for m in CITE_RE.finditer(text):
        for x in m.group(1).split(","):
            n = int(x)
            if n in valid and n not in nums:
                nums.append(n)
    return nums


def strip_invalid_citations(text: str, valid: set[int]) -> str:
    def fix(m: re.Match) -> str:
        keep = [x.strip() for x in m.group(1).split(",") if int(x) in valid]
        return f"[{', '.join(keep)}]" if keep else ""

    return CITE_RE.sub(fix, text)


def retrieval_only(question: str, sources: list[Source]) -> Answer:
    if not sources:
        text = "I couldn't find anything about that in the safety documents or incident history."
    else:
        lines = [
            "The language model isn't configured (GROQ_API_KEY), so here are the most relevant passages "
            "instead of a written answer:"
        ]
        lines += [f"- {s.title} [{s.n}]" for s in sources[:4]]
        text = "\n".join(lines)
    return Answer(text, sources, [s.n for s in sources[:4]], "retrieval_only")


async def answer(
    db: AsyncDatabase,
    question: str,
    history: list[dict[str, str]] | None = None,
    tz: str = "UTC",
    llm: LLM | None = None,
) -> Answer:
    try:
        hits = await asyncio.to_thread(retrieve, question, get_settings().rag_top_k)
    except Exception:  # noqa: BLE001 - e.g. models still downloading; counts still work
        log.exception("retrieval_failed")
        hits = []
    sources = [_hit_to_source(i, h) for i, h in enumerate(hits, start=1)]
    llm = llm if llm is not None else get_llm()
    if llm is None:
        return retrieval_only(question, sources)

    today = datetime.now(ZoneInfo(tz)).strftime("%A %d %B %Y")
    messages: list[dict[str, Any]] = [{"role": "system", "content": f"{SYSTEM_PROMPT}\n\nToday is {today} ({tz})."}]
    for turn in (history or [])[-6:]:
        messages.append({"role": turn["role"], "content": turn["content"][:2000]})
    messages.append(
        {
            "role": "user",
            "content": f"Question: {question}\n\nSources:\n{_sources_block(sources) or '(no matching passages)'}",
        }
    )
    tool_log: list[dict[str, Any]] = []
    for _ in range(MAX_TOOL_ROUNDS + 1):
        msg = await llm.chat(messages, tools=[COUNT_TOOL] if len(tool_log) < MAX_TOOL_ROUNDS else None)
        calls = msg.get("tool_calls") or []
        if not calls:
            break
        messages.append(
            {
                "role": "assistant",
                "content": msg.get("content") or "",
                "tool_calls": [
                    {"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": c["arguments"]}}
                    for c in calls
                ],
            }
        )
        for c in calls:
            try:
                args = json.loads(c["arguments"] or "{}")
                if c["name"] != "count_incidents":
                    raise ValueError(f"unknown tool {c['name']}")
                result = await count_incidents(db, args, tz)
                src = _query_source(len(sources) + 1, args, result)
                sources.append(src)
                content = json.dumps({"source_number": src.n, **result})
                tool_log.append({"name": c["name"], "arguments": args, "source": src.n, "total": result["total"]})
            except (ValueError, TypeError) as exc:
                content = json.dumps({"error": str(exc)})
                tool_log.append({"name": c["name"], "error": str(exc)})
            messages.append({"role": "tool", "tool_call_id": c["id"], "content": content})
    text = (msg.get("content") or "").strip()
    if not text:
        raise LLMError("The language model returned an empty answer. Try rephrasing.")
    valid = {s.n for s in sources}
    text = strip_invalid_citations(text, valid)
    return Answer(text, sources, cited_numbers(text, valid), "llm", tool_log, getattr(llm, "model_used", llm.model))
