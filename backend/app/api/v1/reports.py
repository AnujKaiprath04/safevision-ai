"""Daily and weekly safety reports, generated as PDFs by the background worker."""

from datetime import UTC, datetime
from typing import Annotated, Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import FileResponse

from app.api.deps import Db, StreamUser, require_roles
from app.core.errors import FieldValidationError, ForbiddenError, NotFoundError
from app.core.rate_limit import client_ip
from app.models.common import parse_object_id
from app.models.copilot import ReportIn, ReportOut
from app.models.user import Role
from app.reports.facts import report_period
from app.reports.service import summary
from app.services import audit_service, jobs
from app.services.storage import path_for

router = APIRouter(prefix="/reports", tags=["reports"])
Manager = Annotated[dict[str, Any], Depends(require_roles(Role.ADMIN, Role.MANAGER))]
TITLES = {"daily": "Daily safety report", "weekly": "Weekly safety report"}
LIST_FIELDS = {"facts": 0}


@router.post("", response_model=ReportOut, status_code=status.HTTP_202_ACCEPTED, summary="Generate a report in the background")
async def create_report(body: ReportIn, request: Request, user: Manager, db: Db) -> ReportOut:
    try:
        ZoneInfo(body.tz)
    except (ZoneInfoNotFoundError, ValueError):
        raise FieldValidationError("tz", "Unknown time zone") from None
    since, until, label = report_period(body.kind, body.day, body.tz)
    if since > datetime.now(UTC):
        raise FieldValidationError("day", "That period has not started yet")
    doc = {
        "kind": body.kind,
        "title": TITLES[body.kind],
        "period_label": label,
        "since": since,
        "until": until,
        "tz": body.tz,
        "status": "queued",
        "requested_by": user["_id"],
        "requested_by_name": user.get("name"),
        "created_at": datetime.now(UTC),
    }
    doc["_id"] = (await db.reports.insert_one(doc)).inserted_id
    await audit_service.record(
        db, action="report.create", entity_type="report", entity_id=str(doc["_id"]), actor=user, ip=client_ip(request)
    )
    await jobs.enqueue("generate_report", str(doc["_id"]))
    return ReportOut.model_validate(summary(await db.reports.find_one({"_id": doc["_id"]}, LIST_FIELDS)))


@router.get("", response_model=list[ReportOut], summary="Recent reports, newest first")
async def list_reports(user: Manager, db: Db, limit: Annotated[int, Query(ge=1, le=100)] = 30) -> list[ReportOut]:
    cursor = db.reports.find({}, LIST_FIELDS).sort("created_at", -1).limit(limit)
    return [ReportOut.model_validate(summary(d)) async for d in cursor]


@router.get("/{report_id}", response_model=ReportOut, summary="One report (poll this while it is generating)")
async def get_report(report_id: str, user: Manager, db: Db) -> ReportOut:
    doc = await db.reports.find_one({"_id": parse_object_id(report_id, "Report")}, LIST_FIELDS)
    if not doc:
        raise NotFoundError("Report not found")
    return ReportOut.model_validate(summary(doc))


@router.get("/{report_id}/pdf", summary="Download the PDF (token in query, for links)")
async def report_pdf(report_id: str, user: StreamUser, db: Db) -> FileResponse:
    if user.get("role") not in (Role.ADMIN.value, Role.MANAGER.value):
        raise ForbiddenError("Reports are for managers and admins")
    doc = await db.reports.find_one({"_id": parse_object_id(report_id, "Report")}, LIST_FIELDS)
    if not doc or not doc.get("file_key"):
        raise NotFoundError("Report not found or not ready")
    path = path_for(doc["file_key"])
    if not path.is_file():
        raise NotFoundError("The PDF is missing")
    day = doc["since"].astimezone(ZoneInfo(doc["tz"])).strftime("%Y-%m-%d")
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=f"safevision-{doc['kind']}-{day}.pdf",
        content_disposition_type="inline",
        headers={"Cache-Control": "private, max-age=600", "X-Content-Type-Options": "nosniff"},
    )
