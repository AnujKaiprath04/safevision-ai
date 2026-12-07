"""Shift handover summaries: written automatically after each shift, or on demand for the shift so far."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Query, Request, status

from app.api.deps import CurrentUser, Db
from app.core.config import get_settings
from app.core.errors import ConflictError, NotFoundError
from app.core.rate_limit import client_ip
from app.models.common import parse_object_id
from app.models.copilot import HandoverIn, HandoverOut, HandoverReceiveIn
from app.reports.handover import new_handover, parse_shift_starts, previous_shift, shift_containing
from app.services import audit_service, jobs

router = APIRouter(prefix="/handovers", tags=["handovers"])


@router.post(
    "", response_model=HandoverOut, status_code=status.HTTP_202_ACCEPTED, summary="Prepare a handover summary in the background"
)
async def create_handover(body: HandoverIn, request: Request, user: CurrentUser, db: Db) -> HandoverOut:
    s = get_settings()
    now = datetime.now(UTC)
    starts = parse_shift_starts(s.shift_starts)
    if body.shift == "current":
        start, end = shift_containing(now, starts, s.site_timezone)
        until = now
    else:
        start, end = previous_shift(now, starts, s.site_timezone)
        until = end
    doc = new_handover(start, end, until, s.site_timezone, "manual", user)
    doc["_id"] = (await db.handovers.insert_one(doc)).inserted_id
    await audit_service.record(
        db, action="handover.create", entity_type="handover", entity_id=str(doc["_id"]), actor=user, ip=client_ip(request)
    )
    await jobs.enqueue("generate_handover", str(doc["_id"]))
    return HandoverOut.model_validate(await db.handovers.find_one({"_id": doc["_id"]}))


@router.get("", response_model=list[HandoverOut], summary="Recent handover summaries, newest shift first")
async def list_handovers(user: CurrentUser, db: Db, limit: Annotated[int, Query(ge=1, le=100)] = 30) -> list[HandoverOut]:
    cursor = db.handovers.find({}).sort([("shift_start", -1), ("created_at", -1)]).limit(limit)
    return [HandoverOut.model_validate(d) async for d in cursor]


@router.get("/{handover_id}", response_model=HandoverOut, summary="One handover summary (poll while it is generating)")
async def get_handover(handover_id: str, user: CurrentUser, db: Db) -> HandoverOut:
    doc = await db.handovers.find_one({"_id": parse_object_id(handover_id, "Handover")})
    if not doc:
        raise NotFoundError("Handover not found")
    return HandoverOut.model_validate(doc)


@router.post("/{handover_id}/receive", response_model=HandoverOut, summary="Incoming lead confirms they have read it")
async def receive_handover(handover_id: str, body: HandoverReceiveIn, request: Request, user: CurrentUser, db: Db) -> HandoverOut:
    oid = parse_object_id(handover_id, "Handover")
    doc = await db.handovers.find_one({"_id": oid}, {"status": 1, "received_at": 1})
    if not doc:
        raise NotFoundError("Handover not found")
    if doc["status"] != "ready":
        raise ConflictError("The summary is not ready yet")
    note = (body.note or "").strip() or None
    res = await db.handovers.update_one(
        {"_id": oid, "received_at": None},
        {
            "$set": {
                "received_by": user["_id"],
                "received_by_name": user.get("name"),
                "received_at": datetime.now(UTC),
                "received_note": note,
            }
        },
    )
    if res.modified_count == 0:
        raise ConflictError("Someone has already marked this handover as received")
    await audit_service.record(
        db,
        action="handover.receive",
        entity_type="handover",
        entity_id=handover_id,
        actor=user,
        changes={"note": note} if note else None,
        ip=client_ip(request),
    )
    return HandoverOut.model_validate(await db.handovers.find_one({"_id": oid}))
