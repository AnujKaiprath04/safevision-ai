"""Analytics: KPIs, trends, zone x hour heatmap, per-camera comparison, violation types, CSV export.

All endpoints take `from`, `to` (ISO datetimes; default: the last 7 days), `tz` (IANA name, used for
day and hour buckets; default UTC) and an optional `camera_id`.
"""

from datetime import UTC, datetime, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse

from app.api.deps import CurrentUser, Db, require_roles
from app.core.errors import FieldValidationError
from app.core.rate_limit import client_ip
from app.models.analytics import CameraComparison, Heatmap, Kpis, Range, Trends, ViolationBreakdown
from app.models.common import parse_object_id
from app.models.user import Role
from app.services import analytics_service as svc
from app.services import audit_service
from app.services.analytics_service import Scope

# Managers and admins only, matching the navigation (officers work from the dashboard and alerts).
router = APIRouter(prefix="/analytics", tags=["analytics"], dependencies=[Depends(require_roles(Role.ADMIN, Role.MANAGER))])

MAX_SPAN = timedelta(days=366)


def get_scope(
    since: Annotated[datetime | None, Query(alias="from")] = None,
    until: Annotated[datetime | None, Query(alias="to")] = None,
    tz: Annotated[str, Query(max_length=64)] = "UTC",
    camera_id: str | None = None,
) -> Scope:
    try:
        ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError):
        raise FieldValidationError("tz", "Unknown time zone") from None
    until = until or datetime.now(UTC)
    until = until.replace(tzinfo=UTC) if until.tzinfo is None else until.astimezone(UTC)
    since = since or until - timedelta(days=7)
    since = since.replace(tzinfo=UTC) if since.tzinfo is None else since.astimezone(UTC)
    if since >= until:
        raise FieldValidationError("from", "Start must be before end")
    if until - since > MAX_SPAN:
        raise FieldValidationError("from", "The range can be at most 366 days")
    return Scope(since=since, until=until, tz=tz, camera_id=parse_object_id(camera_id, "Camera") if camera_id else None)


ScopeDep = Annotated[Scope, Depends(get_scope)]


def _range(sc: Scope) -> Range:
    return Range(since=sc.since, until=sc.until, tz=sc.tz, camera_id=str(sc.camera_id) if sc.camera_id else None)


@router.get("/kpis", response_model=Kpis, summary="Headline numbers: compliance %, incidents, MTTA, MTTR")
async def kpis(user: CurrentUser, db: Db, sc: ScopeDep) -> Kpis:
    return Kpis(range=_range(sc), **await svc.kpis(db, sc))


@router.get("/trends", response_model=Trends, summary="Incidents by severity and compliance per hour or day")
async def trends(user: CurrentUser, db: Db, sc: ScopeDep) -> Trends:
    return Trends(range=_range(sc), **await svc.trends(db, sc))


@router.get("/heatmap", response_model=Heatmap, summary="Incidents per zone and hour of day")
async def heatmap(user: CurrentUser, db: Db, sc: ScopeDep) -> Heatmap:
    return Heatmap(range=_range(sc), **await svc.heatmap(db, sc))


@router.get("/cameras", response_model=CameraComparison, summary="Per-camera comparison")
async def cameras(user: CurrentUser, db: Db, sc: ScopeDep) -> CameraComparison:
    return CameraComparison(range=_range(sc), cameras=await svc.cameras(db, sc))


@router.get("/violation-types", response_model=ViolationBreakdown, summary="Incidents per violation type")
async def violation_types(user: CurrentUser, db: Db, sc: ScopeDep) -> ViolationBreakdown:
    return ViolationBreakdown(range=_range(sc), violations=await svc.violation_types(db, sc))


@router.get("/export.csv", summary="Incidents in range as CSV (streamed)", response_class=StreamingResponse)
async def export_csv(request: Request, user: CurrentUser, db: Db, sc: ScopeDep) -> StreamingResponse:
    await audit_service.record(
        db,
        action="analytics.export",
        entity_type="incident",
        actor=user,
        changes={"from": sc.since.isoformat(), "to": sc.until.isoformat(), "tz": sc.tz, "camera_id": str(sc.camera_id or "")},
        ip=client_ip(request),
    )
    name = f"safevision-incidents-{sc.since:%Y%m%d}-{sc.until:%Y%m%d}.csv"
    return StreamingResponse(
        svc.export_csv(db, sc),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"},
    )
