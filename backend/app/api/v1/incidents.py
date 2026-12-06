"""Incidents: list, detail, images, status changes; plus the alert WebSocket."""

import asyncio
import contextlib
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse

from app.api.deps import CurrentUser, Db, StreamUser
from app.core.errors import AppError, NotFoundError
from app.core.rate_limit import client_ip
from app.core.security import decode_token
from app.models.common import Page, PageParams, parse_object_id, parse_sort
from app.models.incident import IncidentActionIn, IncidentOut, IncidentSummary, LatencyStats, OpenCounts, Rule, Severity
from app.services import audit_service, incident_service
from app.services.broadcaster import broadcaster
from app.services.storage import path_for

router = APIRouter(tags=["incidents"])

SORTABLE = {"detected_at", "risk_score", "severity", "status"}


@router.get("/incidents", response_model=Page[IncidentSummary], summary="List incidents")
async def list_incidents(
    user: CurrentUser,
    db: Db,
    status: Annotated[str | None, Query(pattern="^(open|acknowledged|resolved|false_positive|active)$")] = None,
    severity: Severity | None = None,
    camera_id: str | None = None,
    rule: Rule | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    violation: Annotated[str | None, Query(pattern="^[a-z_]{2,32}$")] = None,
    zone: Annotated[str | None, Query(max_length=80, description="Exact zone name")] = None,
    camera_name: Annotated[str | None, Query(max_length=80)] = None,
    sort: str | None = "-detected_at",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Page[IncidentSummary]:
    p = PageParams(page=page, page_size=page_size)
    filt = incident_service.build_filter(
        status=status,
        severity=severity,
        camera_id=parse_object_id(camera_id, "Camera") if camera_id else None,
        rule=rule,
        since=since,
        until=until,
        violation=violation,
        zone_name=zone,
        camera_name=camera_name,
    )
    order = parse_sort(sort, SORTABLE, "-detected_at")
    items, total = await incident_service.list_incidents(db, filt, p.skip, p.page_size, order)
    return Page(items=[IncidentSummary.model_validate(i) for i in items], total=total, page=p.page, page_size=p.page_size)


@router.get("/incidents/summary", response_model=OpenCounts, summary="Open incident counts by severity")
async def summary(user: CurrentUser, db: Db) -> OpenCounts:
    return OpenCounts.model_validate(await incident_service.open_counts(db))


@router.get("/incidents/latency", response_model=LatencyStats, summary="Alert latency (frame captured -> browser socket)")
async def latency(user: CurrentUser) -> LatencyStats:
    return LatencyStats.model_validate(await incident_service.latency_stats())


@router.get("/incidents/{incident_id}", response_model=IncidentOut, summary="Incident detail")
async def get_incident(incident_id: str, user: CurrentUser, db: Db) -> IncidentOut:
    return IncidentOut.model_validate(await incident_service.get_incident(db, parse_object_id(incident_id, "Incident")))


@router.get("/incidents/{incident_id}/image/{kind}", summary="Snapshot or heatmap (JPEG; token in query for <img>)")
async def incident_image(incident_id: str, kind: str, user: StreamUser, db: Db) -> FileResponse:
    if kind not in {"snapshot", "heatmap"}:
        raise NotFoundError("Image not found")
    doc = await incident_service.get_incident(db, parse_object_id(incident_id, "Incident"))
    key = doc.get(f"{kind}_key")
    if not key:
        raise NotFoundError("This image is not ready yet" if kind == "heatmap" else "Image not found")
    path = path_for(key)
    if not path.is_file():
        raise NotFoundError("Image file is missing")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


@router.post(
    "/incidents/{incident_id}/actions", response_model=IncidentOut, summary="Acknowledge, resolve, false positive, reopen"
)
async def act(incident_id: str, body: IncidentActionIn, request: Request, user: CurrentUser, db: Db) -> IncidentOut:
    oid = parse_object_id(incident_id, "Incident")
    before, after = await incident_service.apply_action(db, oid, body.action, body.note, user)
    await audit_service.record(
        db,
        action=f"incident.{body.action.value}",
        entity_type="incident",
        entity_id=incident_id,
        actor=user,
        changes={"before": {"status": before["status"]}, "after": {"status": after["status"]}, "note": body.note},
        ip=client_ip(request),
    )
    return IncidentOut.model_validate(after)


async def ws_user(db, token: str | None) -> dict | None:
    """Validate the ?token= of a WebSocket connection. Returns the user or None."""
    if not token:
        return None
    try:
        payload = decode_token(token, "access")
    except AppError:
        return None
    try:
        user = await db.users.find_one({"_id": parse_object_id(payload["sub"], "User")})
    except AppError:
        return None
    return user if user and user.get("is_active", True) else None


@router.websocket("/ws")
async def alerts_socket(ws: WebSocket, token: str | None = None) -> None:
    """Push channel for alerts. Browsers pass the access token as ?token= (no headers on WebSockets)."""
    from app.core.database import get_db

    user = await ws_user(get_db(), token)
    if user is None:
        await ws.close(code=4401, reason="Please sign in")
        return
    await ws.accept()
    await ws.send_json({"type": "hello", "user": str(user["_id"])})
    broadcaster.add(ws)
    try:
        while True:
            # The client sends "ping" every 25 s; anything else is ignored. A silent client is dropped after 60 s.
            msg = await asyncio.wait_for(ws.receive_text(), timeout=60)
            if msg == "ping":
                await ws.send_text('{"type":"pong"}')
    except (WebSocketDisconnect, TimeoutError, RuntimeError):
        pass
    finally:
        broadcaster.remove(ws)
        with contextlib.suppress(Exception):
            await ws.close()
