"""Incident queries, status changes and feedback."""

from datetime import UTC, datetime
from typing import Any

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase

from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.core.redis import get_redis
from app.ml.keys import ALERT_LATENCY_KEY
from app.models.incident import Action, IncidentStatus
from app.models.user import Role

# action -> (allowed current statuses, new status)
TRANSITIONS: dict[Action, tuple[set[str], str]] = {
    Action.ACKNOWLEDGE: ({IncidentStatus.OPEN}, IncidentStatus.ACKNOWLEDGED),
    Action.RESOLVE: ({IncidentStatus.OPEN, IncidentStatus.ACKNOWLEDGED}, IncidentStatus.RESOLVED),
    Action.FALSE_POSITIVE: ({IncidentStatus.OPEN, IncidentStatus.ACKNOWLEDGED}, IncidentStatus.FALSE_POSITIVE),
    Action.REOPEN: ({IncidentStatus.RESOLVED, IncidentStatus.FALSE_POSITIVE}, IncidentStatus.OPEN),
}
CLOSING = {Action.RESOLVE, Action.FALSE_POSITIVE}
PAST_TENSE = {
    Action.ACKNOWLEDGE: "acknowledged",
    Action.RESOLVE: "resolved",
    Action.FALSE_POSITIVE: "marked as false positive",
    Action.REOPEN: "reopened",
}


def to_summary(doc: dict[str, Any]) -> dict[str, Any]:
    return {**doc, "has_heatmap": bool(doc.get("heatmap_key")), "has_snapshot": bool(doc.get("snapshot_key"))}


def build_filter(
    status: str | None = None,
    severity: str | None = None,
    camera_id: ObjectId | None = None,
    rule: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    violation: str | None = None,
    zone_name: str | None = None,
    camera_name: str | None = None,
) -> dict[str, Any]:
    f: dict[str, Any] = {}
    if status == "active":
        f["status"] = {"$in": [IncidentStatus.OPEN, IncidentStatus.ACKNOWLEDGED]}
    elif status:
        f["status"] = status
    if severity:
        f["severity"] = severity
    if camera_id:
        f["camera_id"] = camera_id
    if rule:
        f["rule"] = rule
    if violation:
        f["violation"] = violation
    if zone_name:
        f["zone_name"] = zone_name
    if camera_name:
        f["camera_name"] = camera_name
    if since or until:
        f["detected_at"] = {k: v for k, v in (("$gte", since), ("$lt", until)) if v}
    return f


async def list_incidents(
    db: AsyncDatabase, filt: dict[str, Any], skip: int, limit: int, sort: list[tuple[str, int]]
) -> tuple[list[dict], int]:
    total = await db.incidents.count_documents(filt)
    cursor = db.incidents.find(filt, projection={"rule_trace": 0, "history": 0, "risk": 0}).sort(sort).skip(skip).limit(limit)
    return [to_summary(d) async for d in cursor], total


async def get_incident(db: AsyncDatabase, incident_id: ObjectId) -> dict[str, Any]:
    doc = await db.incidents.find_one({"_id": incident_id})
    if not doc:
        raise NotFoundError("Incident not found")
    return to_summary(doc)


async def apply_action(
    db: AsyncDatabase, incident_id: ObjectId, action: Action, note: str | None, user: dict
) -> tuple[dict, dict]:
    """Returns (before, after). Raises a 409 if the action does not fit the current status."""
    doc = await get_incident(db, incident_id)
    allowed, new_status = TRANSITIONS[action]
    if action == Action.REOPEN and user["role"] not in {Role.ADMIN, Role.MANAGER}:
        raise ForbiddenError("Only managers and admins can reopen an incident")
    if doc["status"] not in allowed:
        raise ConflictError(
            f"This incident is {doc['status'].replace('_', ' ')}, so it can't be {PAST_TENSE[action]}",
            code="invalid_transition",
        )
    now = datetime.now(UTC)
    entry = {"action": action.value, "at": now, "by": user["_id"], "by_name": user.get("name"), "note": note}
    update: dict[str, Any] = {"$set": {"status": new_status, "updated_at": now}, "$push": {"history": entry}}
    # Timestamps for MTTA / MTTR (Phase 4). Closing without acknowledging counts as acknowledging.
    if action == Action.ACKNOWLEDGE or (action in CLOSING and not doc.get("acknowledged_at")):
        update["$set"]["acknowledged_at"] = now
    if action in CLOSING:
        update["$set"]["closed_at"] = now
    if action == Action.FALSE_POSITIVE:
        update["$set"]["feedback"] = {"label": "false_positive", "note": note, "by": user["_id"], "at": now}
    if action == Action.REOPEN:
        update["$set"]["feedback"] = None
        update["$set"]["closed_at"] = None
    # Guard on the old status so two people clicking at once can't both win.
    after = await db.incidents.find_one_and_update(
        {"_id": incident_id, "status": doc["status"]}, update, return_document=ReturnDocument.AFTER
    )
    if after is None:
        raise ConflictError("Someone else just updated this incident. Refresh and try again.", code="conflict")
    if action == Action.FALSE_POSITIVE:
        # Kept for retraining: which detections the model got wrong, with the frame on disk.
        await db.feedback.insert_one(
            {
                "incident_id": incident_id,
                "camera_id": doc["camera_id"],
                "label": "false_positive",
                "violation": doc["violation"],
                "confidence": doc["confidence"],
                "bbox": doc["bbox"],
                "snapshot_key": doc.get("snapshot_key"),
                "frame_key": doc.get("frame_key"),
                "frame_detections": doc.get("frame_detections") or [],
                "model_version": doc.get("model_version"),
                "note": note,
                "by": user["_id"],
                "at": now,
            }
        )
    elif action == Action.REOPEN:
        await db.feedback.delete_many({"incident_id": incident_id})
    return doc, to_summary(after)


async def open_counts(db: AsyncDatabase) -> dict[str, Any]:
    active = {"status": {"$in": [IncidentStatus.OPEN, IncidentStatus.ACKNOWLEDGED]}}
    by_sev = {s: 0 for s in ("low", "medium", "high", "critical")}
    async for row in await db.incidents.aggregate([{"$match": active}, {"$group": {"_id": "$severity", "n": {"$sum": 1}}}]):
        by_sev[row["_id"]] = row["n"]
    midnight = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    today = await db.incidents.count_documents({"detected_at": {"$gte": midnight}})
    return {"total": sum(by_sev.values()), "by_severity": by_sev, "today": today}


async def latency_stats() -> dict[str, Any]:
    raw = await get_redis().lrange(ALERT_LATENCY_KEY, 0, -1)
    values = sorted(float(v) for v in raw)
    if not values:
        return {"samples": 0, "p50_ms": None, "p95_ms": None, "max_ms": None, "under_1s_share": None}

    def pct(p: float) -> float:
        return round(values[min(len(values) - 1, int(p * (len(values) - 1) + 0.5))], 1)

    return {
        "samples": len(values),
        "p50_ms": pct(0.5),
        "p95_ms": pct(0.95),
        "max_ms": round(values[-1], 1),
        "under_1s_share": round(sum(v < 1000 for v in values) / len(values), 4),
    }
