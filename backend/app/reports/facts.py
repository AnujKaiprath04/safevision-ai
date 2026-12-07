"""The numbers in a report, computed with the same aggregations as the analytics page."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from pymongo.asynchronous.database import AsyncDatabase

from app.services import analytics_service as analytics
from app.services.analytics_service import Scope


def report_period(kind: str, day: date, tz: str) -> tuple[datetime, datetime, str]:
    """Daily: that local day. Weekly: the Monday-Sunday week containing `day`."""
    z = ZoneInfo(tz)
    if kind == "daily":
        start = datetime.combine(day, time(0), tzinfo=z)
        end = start + timedelta(days=1)
        label = start.strftime("%A %d %B %Y")
    else:
        monday = day - timedelta(days=day.weekday())
        start = datetime.combine(monday, time(0), tzinfo=z)
        end = datetime.combine(monday + timedelta(days=7), time(0), tzinfo=z)
        label = f"Week of {start.strftime('%d %B %Y')} to {(end - timedelta(days=1)).strftime('%d %B %Y')}"
    return start.astimezone(UTC), end.astimezone(UTC), label


async def build_facts(db: AsyncDatabase, since: datetime, until: datetime, tz: str) -> dict[str, Any]:
    sc = Scope(since=since, until=until, tz=tz)
    k = await analytics.kpis(db, sc)
    trends = await analytics.trends(db, sc)
    heat = await analytics.heatmap(db, sc)
    cams = await analytics.cameras(db, sc)
    viol = await analytics.violation_types(db, sc)
    top_zone = heat["rows"][0] if heat["rows"] else None
    peak_hour = None
    if heat["rows"]:
        totals = [sum(r["hours"][h] for r in heat["rows"]) for h in range(24)]
        peak_hour = max(range(24), key=lambda h: totals[h]) if any(totals) else None
    return {
        "kpis": {key: k[key] for key in k if key != "range"},
        "trend_unit": trends["unit"],
        "trend": [
            {
                "start": p["start"].isoformat(),
                "label": p["start"].astimezone(ZoneInfo(tz)).strftime("%a %d %b" if trends["unit"] == "day" else "%H:%M"),
                **{s: p[s] for s in ("critical", "high", "medium", "low", "total")},
                "compliance": p["compliance"],
            }
            for p in trends["points"]
        ],
        "zones": [{"zone": r["zone_name"], "camera": r["camera_name"], "incidents": r["total"]} for r in heat["rows"][:8]],
        "top_zone": {"zone": top_zone["zone_name"], "incidents": top_zone["total"]} if top_zone else None,
        "peak_hour": peak_hour,
        "cameras": [
            {key: c[key] for key in ("camera_name", "incidents", "severe", "open", "compliance", "mtta_s", "mttr_s")}
            for c in cams
        ],
        "violations": [{key: v[key] for key in ("label", "incidents", "avg_risk", "false_positive_rate")} for v in viol],
    }
