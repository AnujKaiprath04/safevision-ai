"""Analytics: KPIs, trends, zone x hour heatmap, per-camera and per-violation breakdowns, CSV export.

Every function takes a `Scope` (time range, IANA time zone, optional camera). Counting is done
by MongoDB aggregation pipelines; Python only fills empty buckets and does the final division,
so the tests can check each number against a direct query.

Definitions (also shown in the UI):
- Compliance %: person-frames in PPE-required zones where the person had all required PPE,
  divided by all person-frames there (from the `compliance` collection the worker writes).
- MTTA: mean time from detection to acknowledgement (closing without acknowledging counts).
- MTTR: mean time from detection to resolution, over incidents resolved (not false positives).
- False-positive rate: false positives / (resolved + false positives), i.e. among reviewed incidents.
"""

from __future__ import annotations

import csv
import io
from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from datetime import UTC, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from bson import ObjectId
from pymongo.asynchronous.database import AsyncDatabase

from app.models.incident import IncidentStatus

SEVERITIES = ("critical", "high", "medium", "low")
ACTIVE = [IncidentStatus.OPEN.value, IncidentStatus.ACKNOWLEDGED.value]
EXPORT_LIMIT = 100_000


@dataclass(frozen=True)
class Scope:
    since: datetime
    until: datetime
    tz: str = "UTC"
    camera_id: ObjectId | None = None

    @property
    def zone(self) -> ZoneInfo:
        return ZoneInfo(self.tz)

    @property
    def previous(self) -> Scope:
        """The same-length period just before this one (for deltas)."""
        return replace(self, since=self.since - (self.until - self.since), until=self.since)

    def match(self, field: str = "detected_at") -> dict[str, Any]:
        f: dict[str, Any] = {field: {"$gte": self.since, "$lt": self.until}}
        if self.camera_id is not None:
            f["camera_id"] = self.camera_id
        return f


def _utc(d: datetime) -> datetime:
    return d.replace(tzinfo=UTC) if d.tzinfo is None else d.astimezone(UTC)


def _ratio(num: float, den: float, digits: int = 4) -> float | None:
    return round(num / den, digits) if den else None


def _ms_to_s(ms: float | None) -> float | None:
    return round(ms / 1000, 1) if ms is not None else None


async def _one(db: AsyncDatabase, coll: str, pipeline: list[dict]) -> dict[str, Any]:
    async for row in await db[coll].aggregate(pipeline):
        return row
    return {}


def _duration_group(end_field: str) -> dict[str, Any]:
    return {"_id": None, "avg_ms": {"$avg": {"$subtract": [f"${end_field}", "$detected_at"]}}, "n": {"$sum": 1}}


async def compliance_totals(db: AsyncDatabase, sc: Scope, group_by: str | None = None) -> dict[Any, tuple[int, int]]:
    """{group key: (person_frames, compliant_frames)}; key None when not grouped."""
    pipeline: list[dict] = [
        {"$match": sc.match("bucket")},
        {
            "$group": {
                "_id": f"${group_by}" if group_by else None,
                "people": {"$sum": "$person_frames"},
                "ok": {"$sum": "$compliant_frames"},
            }
        },
    ]
    return {row["_id"]: (row["people"], row["ok"]) async for row in await db.compliance.aggregate(pipeline)}


# ---- KPIs -----------------------------------------------------------------------------------


async def kpis(db: AsyncDatabase, sc: Scope) -> dict[str, Any]:
    row = await _one(
        db,
        "incidents",
        [
            {"$match": sc.match()},
            {
                "$facet": {
                    "total": [{"$count": "n"}],
                    "severity": [{"$group": {"_id": "$severity", "n": {"$sum": 1}}}],
                    "status": [{"$group": {"_id": "$status", "n": {"$sum": 1}}}],
                    "demo": [{"$match": {"demo": True}}, {"$count": "n"}],
                    "mtta": [{"$match": {"acknowledged_at": {"$ne": None}}}, {"$group": _duration_group("acknowledged_at")}],
                    "mttr": [
                        {"$match": {"status": IncidentStatus.RESOLVED.value, "closed_at": {"$ne": None}}},
                        {"$group": _duration_group("closed_at")},
                    ],
                }
            },
        ],
    )
    total = row["total"][0]["n"] if row.get("total") else 0
    by_sev = {s: 0 for s in SEVERITIES} | {r["_id"]: r["n"] for r in row.get("severity", [])}
    by_status = {r["_id"]: r["n"] for r in row.get("status", [])}
    mtta = row["mtta"][0] if row.get("mtta") else {}
    mttr = row["mttr"][0] if row.get("mttr") else {}
    resolved, fp = by_status.get("resolved", 0), by_status.get("false_positive", 0)

    previous_total = await db.incidents.count_documents(sc.previous.match())
    people, ok = (await compliance_totals(db, sc)).get(None, (0, 0))
    prev_people, prev_ok = (await compliance_totals(db, sc.previous)).get(None, (0, 0))

    now_local = datetime.now(sc.zone)
    midnight = datetime.combine(now_local.date(), time(0), tzinfo=sc.zone).astimezone(UTC)
    cam = {"camera_id": sc.camera_id} if sc.camera_id else {}
    today = await db.incidents.count_documents({"detected_at": {"$gte": midnight}, **cam})
    open_now = await db.incidents.count_documents({"status": {"$in": ACTIVE}, **cam})

    return {
        "incidents": total,
        "incidents_previous": previous_total,
        "by_severity": by_sev,
        "severe": by_sev["critical"] + by_sev["high"],
        "open_now": open_now,
        "incidents_today": today,
        "compliance": _ratio(ok, people),
        "compliance_previous": _ratio(prev_ok, prev_people),
        "person_frames": people,
        "mtta_s": _ms_to_s(mtta.get("avg_ms")),
        "mtta_n": mtta.get("n", 0),
        "mttr_s": _ms_to_s(mttr.get("avg_ms")),
        "mttr_n": mttr.get("n", 0),
        "false_positive_rate": _ratio(fp, resolved + fp),
        "reviewed": resolved + fp,
        "demo_incidents": row["demo"][0]["n"] if row.get("demo") else 0,
    }


# ---- trends ---------------------------------------------------------------------------------


def bucket_unit(sc: Scope) -> str:
    return "hour" if sc.until - sc.since <= timedelta(days=2) else "day"


def bucket_starts(sc: Scope, unit: str) -> list[datetime]:
    """Local bucket starts covering [since, until), as UTC instants (DST-safe for days)."""
    z = sc.zone
    out: list[datetime] = []
    if unit == "day":
        d, last = sc.since.astimezone(z).date(), (sc.until - timedelta(microseconds=1)).astimezone(z).date()
        while d <= last:
            out.append(datetime.combine(d, time(0), tzinfo=z).astimezone(UTC))
            d += timedelta(days=1)
    else:
        t = sc.since.astimezone(z).replace(minute=0, second=0, microsecond=0).astimezone(UTC)
        while t < sc.until:
            out.append(t)
            t += timedelta(hours=1)
    return out


async def trends(db: AsyncDatabase, sc: Scope) -> dict[str, Any]:
    unit = bucket_unit(sc)
    trunc = {"$dateTrunc": {"date": "$detected_at", "unit": unit, "timezone": sc.tz}}
    counts: dict[datetime, dict[str, int]] = {}
    pipeline = [{"$match": sc.match()}, {"$group": {"_id": {"t": trunc, "s": "$severity"}, "n": {"$sum": 1}}}]
    async for r in await db.incidents.aggregate(pipeline):
        counts.setdefault(_utc(r["_id"]["t"]), {})[r["_id"]["s"]] = r["n"]

    comp: dict[datetime, tuple[int, int]] = {}
    ctrunc = {"$dateTrunc": {"date": "$bucket", "unit": unit, "timezone": sc.tz}}
    cpipe = [
        {"$match": sc.match("bucket")},
        {"$group": {"_id": ctrunc, "people": {"$sum": "$person_frames"}, "ok": {"$sum": "$compliant_frames"}}},
    ]
    async for r in await db.compliance.aggregate(cpipe):
        comp[_utc(r["_id"])] = (r["people"], r["ok"])

    points = []
    for start in bucket_starts(sc, unit):
        c = counts.get(start, {})
        people, ok = comp.get(start, (0, 0))
        points.append(
            {
                "start": start,
                **{s: c.get(s, 0) for s in SEVERITIES},
                "total": sum(c.values()),
                "compliance": _ratio(ok, people),
                "person_frames": people,
            }
        )
    return {"unit": unit, "points": points}


# ---- zone x hour heatmap ------------------------------------------------------------------


async def heatmap(db: AsyncDatabase, sc: Scope) -> dict[str, Any]:
    pipeline = [
        {"$match": sc.match()},
        {
            "$group": {
                "_id": {"zone": "$zone_id", "hour": {"$hour": {"date": "$detected_at", "timezone": sc.tz}}},
                "zone_name": {"$first": "$zone_name"},
                "camera_name": {"$first": "$camera_name"},
                "n": {"$sum": 1},
            }
        },
    ]
    rows: dict[Any, dict[str, Any]] = {}
    async for r in await db.incidents.aggregate(pipeline):
        zid = r["_id"]["zone"]
        row = rows.setdefault(
            zid,
            {
                "zone_id": str(zid) if zid else None,
                "zone_name": r["zone_name"] or "Outside any zone",
                "camera_name": r["camera_name"],
                "hours": [0] * 24,
            },
        )
        row["hours"][r["_id"]["hour"]] += r["n"]
    out = sorted(rows.values(), key=lambda x: (-sum(x["hours"]), x["zone_name"]))
    for row in out:
        row["total"] = sum(row["hours"])
    return {"rows": out, "max": max((max(r["hours"]) for r in out), default=0)}


# ---- per camera ---------------------------------------------------------------------------


async def cameras(db: AsyncDatabase, sc: Scope) -> list[dict[str, Any]]:
    pipeline = [
        {"$match": sc.match()},
        {
            "$group": {
                "_id": "$camera_id",
                "incidents": {"$sum": 1},
                "severe": {"$sum": {"$cond": [{"$in": ["$severity", ["critical", "high"]]}, 1, 0]}},
                "open": {"$sum": {"$cond": [{"$in": ["$status", ACTIVE]}, 1, 0]}},
                "resolved": {"$sum": {"$cond": [{"$eq": ["$status", "resolved"]}, 1, 0]}},
                "false_positives": {"$sum": {"$cond": [{"$eq": ["$status", "false_positive"]}, 1, 0]}},
                "mtta_ms": {
                    "$avg": {
                        "$cond": [{"$ne": ["$acknowledged_at", None]}, {"$subtract": ["$acknowledged_at", "$detected_at"]}, None]
                    }
                },
                "mttr_ms": {
                    "$avg": {
                        "$cond": [
                            {"$and": [{"$eq": ["$status", "resolved"]}, {"$ne": ["$closed_at", None]}]},
                            {"$subtract": ["$closed_at", "$detected_at"]},
                            None,
                        ]
                    }
                },
            }
        },
    ]
    stats = {r["_id"]: r async for r in await db.incidents.aggregate(pipeline)}
    comp = await compliance_totals(db, sc, group_by="camera_id")
    cam_filter = {"_id": sc.camera_id} if sc.camera_id else {}
    out = []
    async for cam in db.cameras.find(cam_filter, projection={"name": 1, "location": 1, "is_demo": 1}):
        s = stats.get(cam["_id"], {})
        people, ok = comp.get(cam["_id"], (0, 0))
        reviewed = s.get("resolved", 0) + s.get("false_positives", 0)
        out.append(
            {
                "camera_id": str(cam["_id"]),
                "camera_name": cam["name"],
                "location": cam.get("location"),
                "incidents": s.get("incidents", 0),
                "severe": s.get("severe", 0),
                "open": s.get("open", 0),
                "false_positive_rate": _ratio(s.get("false_positives", 0), reviewed),
                "mtta_s": _ms_to_s(s.get("mtta_ms")),
                "mttr_s": _ms_to_s(s.get("mttr_ms")),
                "compliance": _ratio(ok, people),
            }
        )
    return sorted(out, key=lambda r: (-r["incidents"], r["camera_name"]))


# ---- per violation type -------------------------------------------------------------------


async def violation_types(db: AsyncDatabase, sc: Scope) -> list[dict[str, Any]]:
    pipeline = [
        {"$match": sc.match()},
        {
            "$group": {
                "_id": "$violation",
                "label": {"$first": "$title"},
                "rule": {"$first": "$rule"},
                "incidents": {"$sum": 1},
                "false_positives": {"$sum": {"$cond": [{"$eq": ["$status", "false_positive"]}, 1, 0]}},
                "reviewed": {"$sum": {"$cond": [{"$in": ["$status", ["resolved", "false_positive"]]}, 1, 0]}},
                "avg_risk": {"$avg": "$risk_score"},
            }
        },
        {"$sort": {"incidents": -1, "_id": 1}},
    ]
    return [
        {
            "violation": r["_id"],
            "label": r["label"],
            "rule": r["rule"],
            "incidents": r["incidents"],
            "false_positive_rate": _ratio(r["false_positives"], r["reviewed"]),
            "avg_risk": round(r["avg_risk"], 1),
        }
        async for r in await db.incidents.aggregate(pipeline)
    ]


# ---- CSV export ---------------------------------------------------------------------------

CSV_COLUMNS = [
    "id",
    "detected_at_utc",
    "detected_at_local",
    "camera",
    "zone",
    "rule",
    "violation",
    "severity",
    "risk_score",
    "confidence",
    "status",
    "minutes_to_acknowledge",
    "minutes_to_close",
    "resolution_note",
    "model_version",
    "demo",
]


def safe_cell(value: Any) -> Any:
    """Stop spreadsheet formula injection: text starting with = + - @ (or a tab/CR) is prefixed with '."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def _minutes(end: datetime | None, start: datetime) -> float | str:
    return round((_utc(end) - _utc(start)).total_seconds() / 60, 1) if end else ""


def csv_row(doc: dict[str, Any], z: ZoneInfo) -> list[Any]:
    at = _utc(doc["detected_at"])
    notes = [h.get("note") for h in doc.get("history") or [] if h.get("action") in ("resolve", "false_positive")]
    return [
        safe_cell(v)
        for v in (
            str(doc["_id"]),
            at.isoformat(timespec="seconds"),
            at.astimezone(z).isoformat(timespec="seconds"),
            doc.get("camera_name") or "",
            doc.get("zone_name") or "",
            doc.get("rule"),
            doc.get("violation"),
            doc.get("severity"),
            doc.get("risk_score"),
            round(doc.get("confidence") or 0, 3),
            doc.get("status"),
            _minutes(doc.get("acknowledged_at"), at),
            _minutes(doc.get("closed_at"), at) if doc.get("status") in ("resolved", "false_positive") else "",
            (notes[-1] or "") if notes else "",
            doc.get("model_version") or "",
            "yes" if doc.get("demo") else "no",
        )
    ]


async def export_csv(db: AsyncDatabase, sc: Scope) -> AsyncIterator[str]:
    """Streams the CSV in chunks of 500 rows so large ranges don't sit in memory."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(CSV_COLUMNS)
    z = sc.zone
    projection = {"rule_trace": 0, "risk": 0, "xai": 0, "timings": 0, "delivery": 0, "bbox": 0, "person_bbox": 0}
    cursor = db.incidents.find(sc.match(), projection=projection).sort("detected_at", 1).limit(EXPORT_LIMIT)
    n = 0
    async for doc in cursor:
        writer.writerow(csv_row(doc, z))
        n += 1
        if n % 500 == 0:
            yield buf.getvalue()
            buf.seek(0)
            buf.truncate()
    yield buf.getvalue()
