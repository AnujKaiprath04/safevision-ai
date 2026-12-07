"""Shift handover summary: what the next shift lead needs to know when they take over.

Facts are computed from the incidents collection as it stood at the end of the shift (an incident
counts as open at handover if it was detected before the shift ended and was not closed by then),
so a summary written late, or regenerated, still describes that moment. The narrative goes
through the same number validator as reports: the LLM may only use numbers from the facts, gets
one retry, and otherwise a fixed template is used.

A Celery beat job calls `ensure_scheduled` every few minutes; it writes one summary per finished
shift (a unique index makes that safe if two beat processes run). Anyone on staff can also
prepare a summary of the current shift so far, and the incoming lead marks a summary as received.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from bson import ObjectId
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.core.config import get_settings
from app.core.logging import get_logger
from app.rag.llm import get_llm
from app.reports.narrative import write_narrative
from app.services.analytics_service import SEVERITIES

log = get_logger(__name__)

OPEN_ITEMS = 10  # open incidents listed by name; the counts cover all of them
SEVERE = ("critical", "high")

PROMPT = """You write the shift handover note for the safety lead taking over a site.

Use ONLY the numbers in the FACTS JSON below. Do not compute new numbers (no sums, differences or
percentages of your own) and do not write any number that is not in the facts. Durations ending in
_s are seconds and may be written in minutes or hours. Avoid numbered lists.
Say first what is still open and needs action, then what happened during the shift.

Return JSON only:
{"summary": "2-3 sentences", "highlights": ["3-5 short points about the shift"],
 "recommendations": ["2-4 concrete actions for the incoming shift, naming the zone or incident"]}

FACTS:
"""


# ---- shifts ----------------------------------------------------------------------------------


def parse_shift_starts(value: str) -> list[time]:
    """'06:00,14:00,22:00' -> sorted times. Raises ValueError on bad input."""
    out = set()
    for part in value.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            hh, mm = part.split(":")
            out.add(time(int(hh), int(mm)))
        except ValueError:
            raise ValueError(f"Shift start '{part}' is not HH:MM") from None
    if not out:
        raise ValueError("At least one shift start time is needed")
    return sorted(out)


def _starts_around(day: date, starts: list[time], z: ZoneInfo) -> list[datetime]:
    return [datetime.combine(day + timedelta(days=d), t, tzinfo=z) for d in (-1, 0, 1) for t in starts]


def shift_containing(at: datetime, starts: list[time], tz: str) -> tuple[datetime, datetime]:
    """(start, end) in UTC of the shift that `at` falls in."""
    z = ZoneInfo(tz)
    local = at.astimezone(z)
    cands = _starts_around(local.date(), starts, z)
    start = max(c for c in cands if c <= local)
    end = min(c for c in cands if c > start)
    return start.astimezone(UTC), end.astimezone(UTC)


def previous_shift(now: datetime, starts: list[time], tz: str) -> tuple[datetime, datetime]:
    current_start, _ = shift_containing(now, starts, tz)
    return shift_containing(current_start - timedelta(seconds=1), starts, tz)


def shift_label(start: datetime, end: datetime, tz: str, so_far: bool = False) -> str:
    z = ZoneInfo(tz)
    s, e = start.astimezone(z), end.astimezone(z)
    if so_far:
        return f"Shift from {s.strftime('%a %d %b %Y, %H:%M')}, so far (to {e.strftime('%H:%M')})"
    return f"Shift {s.strftime('%a %d %b %Y, %H:%M')} to {e.strftime('%H:%M')}"


# ---- facts -------------------------------------------------------------------------------------


async def build_handover_facts(db: AsyncDatabase, since: datetime, until: datetime, tz: str) -> dict[str, Any]:
    z = ZoneInfo(tz)
    in_shift = {"detected_at": {"$gte": since, "$lt": until}}
    by_sev = {s: 0 for s in SEVERITIES}
    async for r in await db.incidents.aggregate([{"$match": in_shift}, {"$group": {"_id": "$severity", "n": {"$sum": 1}}}]):
        if r["_id"] in by_sev:
            by_sev[r["_id"]] = r["n"]
    total = sum(by_sev.values())
    previous = await db.incidents.count_documents({"detected_at": {"$gte": since - (until - since), "$lt": since}})

    violations = [
        {"label": r["_id"], "incidents": r["n"]}
        async for r in await db.incidents.aggregate(
            [{"$match": in_shift}, {"$group": {"_id": "$title", "n": {"$sum": 1}}}, {"$sort": {"n": -1, "_id": 1}}]
        )
    ]
    hotspots = [
        {"zone": r["_id"]["zone"] or "No zone", "camera": r["_id"]["camera"], "incidents": r["n"], "severe": r["severe"]}
        async for r in await db.incidents.aggregate(
            [
                {"$match": in_shift},
                {
                    "$group": {
                        "_id": {"zone": "$zone_name", "camera": "$camera_name"},
                        "n": {"$sum": 1},
                        "severe": {"$sum": {"$cond": [{"$in": ["$severity", list(SEVERE)]}, 1, 0]}},
                    }
                },
                {"$sort": {"n": -1, "severe": -1}},
                {"$limit": 3},
            ]
        )
    ]
    closed = {"closed_at": {"$gte": since, "$lt": until}}
    closed_in_shift = await db.incidents.count_documents({**closed, "status": "resolved"})
    false_positives = await db.incidents.count_documents({**closed, "status": "false_positive"})

    # Open at handover: detected before the end and not closed by then.
    open_at_end = {"detected_at": {"$lt": until}, "$or": [{"closed_at": None}, {"closed_at": {"$gte": until}}]}
    open_docs = [
        d
        async for d in db.incidents.find(
            open_at_end,
            {
                "title": 1,
                "severity": 1,
                "risk_score": 1,
                "zone_name": 1,
                "camera_name": 1,
                "detected_at": 1,
                "acknowledged_at": 1,
            },
        )
    ]
    rank = {s: i for i, s in enumerate(SEVERITIES)}
    open_docs.sort(key=lambda d: (rank.get(d.get("severity"), 9), -(d.get("risk_score") or 0), d["detected_at"]))

    def acked(d: dict) -> bool:
        a = d.get("acknowledged_at")
        return a is not None and _utc(a) < until

    items = [
        {
            "id": str(d["_id"]),
            "title": d.get("title"),
            "severity": d.get("severity"),
            "risk_score": d.get("risk_score"),
            "zone": d.get("zone_name") or "No zone",
            "camera": d.get("camera_name"),
            "detected_label": _utc(d["detected_at"]).astimezone(z).strftime("%a %H:%M"),
            "age_s": round((until - _utc(d["detected_at"])).total_seconds()),
            "acknowledged": acked(d),
        }
        for d in open_docs[:OPEN_ITEMS]
    ]
    oldest = max(((until - _utc(d["detected_at"])).total_seconds() for d in open_docs), default=None)
    return {
        "incidents": total,
        "severe": by_sev["critical"] + by_sev["high"],
        "by_severity": by_sev,
        "previous_shift_incidents": previous,
        "violations": violations,
        "hotspots": hotspots,
        "closed_in_shift": closed_in_shift,
        "false_positives_in_shift": false_positives,
        "open_at_end": len(open_docs),
        "unacknowledged_at_end": sum(not acked(d) for d in open_docs),
        "severe_open_at_end": sum(d.get("severity") in SEVERE for d in open_docs),
        "oldest_open_age_s": round(oldest) if oldest is not None else None,
        "open_items": items,
    }


def _utc(d: datetime) -> datetime:
    return d.replace(tzinfo=UTC) if d.tzinfo is None else d.astimezone(UTC)


def narrative_facts(facts: dict[str, Any]) -> dict[str, Any]:
    """What the LLM sees and the validator allows: everything except database ids (their digits are not facts)."""
    return {**facts, "open_items": [{k: v for k, v in i.items() if k != "id"} for i in facts["open_items"]]}


def _age(seconds: float) -> str:
    return f"{round(seconds / 3600, 1)} hours" if seconds >= 5400 else f"{round(seconds / 60)} minutes"


def _n(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def template_handover(facts: dict[str, Any], label: str) -> dict[str, Any]:
    """Deterministic handover note built only from the facts (the fallback; always validates)."""
    f = facts
    if f["incidents"]:
        summary = (
            f"{label}: {_n(f['incidents'], 'incident')}, {f['severe']} of them high or critical "
            f"(previous shift: {f['previous_shift_incidents']})."
        )
    else:
        summary = f"{label}: no incidents were recorded (previous shift: {f['previous_shift_incidents']})."
    if f["open_at_end"]:
        summary += (
            f" {_n(f['open_at_end'], 'incident')} still open at handover, "
            f"{f['unacknowledged_at_end']} of them not yet acknowledged."
        )
    else:
        summary += " Nothing is open at handover."

    highlights = []
    if f["incidents"]:
        sev = f["by_severity"]
        highlights.append("Severity: " + ", ".join(f"{sev[s]} {s}" for s in SEVERITIES) + ".")
    if f["violations"]:
        v = f["violations"][0]
        highlights.append(f"Most common: {v['label'].lower()} ({v['incidents']}).")
    if f["hotspots"]:
        h = f["hotspots"][0]
        highlights.append(
            f"Busiest zone: {h['zone']} on {h['camera']}, with {_n(h['incidents'], 'incident')} ({h['severe']} high or critical)."
        )
    highlights.append(
        f"Resolved during the shift: {f['closed_in_shift']}; marked false positive: {f['false_positives_in_shift']}."
    )
    if f["oldest_open_age_s"] is not None:
        highlights.append(f"The oldest open incident has waited {_age(f['oldest_open_age_s'])}.")

    recs = []
    if f["unacknowledged_at_end"]:
        recs.append(f"Acknowledge the unacknowledged incidents first ({f['unacknowledged_at_end']}).")
    for i in [i for i in f["open_items"] if i["severity"] in SEVERE][:3]:
        recs.append(f"Follow up '{i['title']}' in {i['zone']} on {i['camera']}, open since {i['detected_label']}.")
    if f["hotspots"]:
        recs.append(f"Keep an eye on {f['hotspots'][0]['zone']}, the busiest zone this shift.")
    if not recs:
        recs.append("No follow-up actions carried over.")
    return {"summary": summary, "highlights": highlights, "recommendations": recs}


# ---- jobs --------------------------------------------------------------------------------------


async def run_handover(db: AsyncDatabase, handover_id: str) -> str:
    oid = ObjectId(handover_id)
    doc = await db.handovers.find_one({"_id": oid})
    if doc is None:
        return "missing"
    await db.handovers.update_one({"_id": oid}, {"$set": {"status": "running", "started_at": datetime.now(UTC)}})
    try:
        facts = await build_handover_facts(db, _utc(doc["shift_start"]), _utc(doc["until"]), doc["tz"])
        narrative, validation = await write_narrative(
            get_llm(), narrative_facts(facts), doc["shift_label"], prompt=PROMPT, template=template_handover
        )
        await db.handovers.update_one(
            {"_id": oid},
            {
                "$set": {
                    "status": "ready",
                    "facts": facts,
                    "narrative": narrative,
                    "validation": validation,
                    "finished_at": datetime.now(UTC),
                    "error": None,
                }
            },
        )
        log.info("handover_ready", handover=handover_id, source=validation["source"], mismatches=len(validation["mismatches"]))
        return "ready"
    except Exception as exc:  # noqa: BLE001 - shown on the handover page
        log.exception("handover_failed", handover=handover_id)
        await db.handovers.update_one({"_id": oid}, {"$set": {"status": "failed", "error": str(exc)[:300]}})
        return "failed"


def new_handover(
    start: datetime, end: datetime, until: datetime, tz: str, source: str, user: dict[str, Any] | None = None
) -> dict[str, Any]:
    so_far = until < end
    return {
        "source": source,
        "shift_start": start,
        "shift_end": end,
        "until": until,
        "tz": tz,
        "shift_label": shift_label(start, until if so_far else end, tz, so_far=so_far),
        "status": "queued",
        "requested_by": user["_id"] if user else None,
        "requested_by_name": user.get("name") if user else "Scheduled",
        "created_at": datetime.now(UTC),
        "received_by": None,
        "received_by_name": None,
        "received_at": None,
        "received_note": None,
    }


async def ensure_scheduled(db: AsyncDatabase, now: datetime | None = None) -> str | None:
    """Write the summary for the shift that just ended, once. Returns its id if this call created it."""
    s = get_settings()
    now = now or datetime.now(UTC)
    start, end = previous_shift(now, parse_shift_starts(s.shift_starts), s.site_timezone)
    if await db.handovers.find_one({"source": "schedule", "shift_start": start}, {"_id": 1}):
        return None
    try:
        res = await db.handovers.insert_one(new_handover(start, end, end, s.site_timezone, "schedule"))
    except DuplicateKeyError:  # another beat process got there first
        return None
    hid = str(res.inserted_id)
    await run_handover(db, hid)
    return hid
