"""Runtime settings, the model selector and the audit log."""

import asyncio
import re
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request, Response
from pydantic import ValidationError

from app.api.deps import AdminUser, CurrentUser, Db, StreamUser
from app.core.errors import FieldValidationError, ForbiddenError
from app.core.rate_limit import client_ip
from app.core.redis import get_redis
from app.ml.feedback import write_set
from app.ml.keys import CONTROL_CHANNEL
from app.models.admin import AuditLogOut, FeedbackStats, ModelOut, SettingsOut, SettingsPatch
from app.models.common import Page, PageParams, parse_object_id, parse_sort
from app.models.user import Role
from app.services import audit_service, settings_service
from app.services.storage import path_for

router = APIRouter(tags=["settings"])


def _out(values: dict[str, Any]) -> SettingsOut:
    return SettingsOut.model_validate({**values, "defaults": settings_service.defaults()})


@router.get("/settings", response_model=SettingsOut, summary="Detection, alert and risk settings in use")
async def get_settings_(user: CurrentUser, db: Db) -> SettingsOut:
    return _out(await settings_service.load(db))


@router.patch("/settings", response_model=SettingsOut, summary="Change settings (cameras restart with the new values)")
async def patch_settings(body: SettingsPatch, request: Request, admin: AdminUser, db: Db) -> SettingsOut:
    patch = body.model_dump(exclude_none=True)
    if "risk_weights" in patch:
        patch["risk_weights"] = {k: v for k, v in patch["risk_weights"].items() if v is not None}
    try:
        values, changes = await settings_service.update(db, patch, admin)
    except ValidationError as exc:
        err = exc.errors()[0]
        field = ".".join(str(p) for p in err["loc"]) or "settings"
        raise FieldValidationError(field, err["msg"].replace("Value error, ", "")) from None
    if changes:
        await audit_service.record(
            db,
            action="settings.update",
            entity_type="settings",
            entity_id="runtime",
            actor=admin,
            changes=changes,
            ip=client_ip(request),
        )
        await get_redis().publish(CONTROL_CHANNEL, "settings:runtime")
    return _out(values)


@router.get("/models", response_model=list[ModelOut], summary="Weights files available to the vision worker")
async def list_models(admin: AdminUser, db: Db) -> list[ModelOut]:
    active = (await settings_service.load(db))["active_model"]
    return [ModelOut.model_validate({**m, "active": m["file"] == active}) for m in settings_service.list_models()]


AUDIT_SORT = {"ts", "action", "actor_email"}


@router.get("/audit-logs", response_model=Page[AuditLogOut], summary="Who did what, and when (admins)")
async def audit_logs(
    admin: AdminUser,
    db: Db,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    action: Annotated[str | None, Query(max_length=60, pattern=r"^[\w.]+$")] = None,
    entity_type: Annotated[str | None, Query(max_length=40, pattern=r"^\w+$")] = None,
    actor_id: str | None = None,
    q: Annotated[str | None, Query(max_length=100, description="Search actor email or entity id")] = None,
    since: datetime | None = None,
    until: datetime | None = None,
    sort: str | None = "-ts",
) -> Page[AuditLogOut]:
    p = PageParams(page=page, page_size=page_size)
    filt: dict[str, Any] = {}
    if action:
        # "incident" matches incident.acknowledge, incident.resolve, ...
        filt["action"] = action if "." in action else {"$regex": f"^{re.escape(action)}\\."}
    if entity_type:
        filt["entity_type"] = entity_type
    if actor_id:
        filt["actor_id"] = parse_object_id(actor_id, "User")
    if q:
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        filt["$or"] = [{"actor_email": rx}, {"entity_id": rx}]
    if since or until:
        filt["ts"] = {k: v for k, v in (("$gte", since), ("$lt", until)) if v}
    total = await db.audit_logs.count_documents(filt)
    cursor = db.audit_logs.find(filt).sort(parse_sort(sort, AUDIT_SORT, "-ts")).skip(p.skip).limit(p.page_size)
    return Page(items=[AuditLogOut.model_validate(d) async for d in cursor], total=total, page=p.page, page_size=p.page_size)


@router.get("/audit-logs/actions", response_model=list[str], summary="Distinct action names, for the filter")
async def audit_actions(admin: AdminUser, db: Db) -> list[str]:
    return sorted(await db.audit_logs.distinct("action"))


# ---- Learning from false positives (Phase 9) --------------------------------------------------


@router.get("/feedback", response_model=FeedbackStats, summary="False-positive feedback collected for retraining")
async def feedback_stats(admin: AdminUser, db: Db) -> FeedbackStats:
    total = await db.feedback.count_documents({"label": "false_positive"})
    with_frame = await db.feedback.count_documents({"label": "false_positive", "frame_key": {"$ne": None}})
    by_violation = {
        r["_id"]: r["n"]
        async for r in await db.feedback.aggregate(
            [{"$match": {"label": "false_positive"}}, {"$group": {"_id": "$violation", "n": {"$sum": 1}}}]
        )
    }
    last = await db.feedback.find_one({"label": "false_positive"}, sort=[("at", -1)])
    return FeedbackStats(total=total, with_frame=with_frame, by_violation=by_violation, last_at=last["at"] if last else None)


@router.get("/feedback/export", summary="Download false positives as a YOLO hard-negative set (zip; token in query)")
async def feedback_export(request: Request, user: StreamUser, db: Db) -> Response:
    if user.get("role") != Role.ADMIN.value:
        raise ForbiddenError("Only admins can export training data")
    rows = [r async for r in db.feedback.find({"label": "false_positive"}).sort("at", 1)]

    def read_frame(key: str) -> bytes | None:
        p = path_for(key)
        return p.read_bytes() if p.is_file() else None

    data, summary = await asyncio.to_thread(write_set, rows, read_frame, settings_service.class_names)
    await audit_service.record(
        db,
        action="feedback.export",
        entity_type="feedback",
        actor=user,
        changes={"examples": summary["examples"]},
        ip=client_ip(request),
    )
    return Response(
        data,
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="safevision-false-positives.zip"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
