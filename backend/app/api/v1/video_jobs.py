"""Offline video analysis: upload a clip, follow its progress, browse what was found on a timeline."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, File, Form, Request, UploadFile, status
from fastapi.responses import FileResponse, Response

from app.api.deps import CurrentUser, Db, StreamUser
from app.core.config import get_settings
from app.core.errors import AppError, ConflictError, FieldValidationError, ForbiddenError, NotFoundError
from app.core.rate_limit import client_ip
from app.models.admin import Timeline, VideoFindingOut, VideoJobOut
from app.models.common import parse_object_id
from app.models.user import Role
from app.services import audit_service, jobs
from app.services.storage import VIDEO_EXTENSIONS, path_for, save_upload
from app.services.storage import delete as delete_file

router = APIRouter(tags=["video analysis"])
PPE_ITEMS = ("helmet", "vest", "mask", "goggles", "gloves", "boots")
MEDIA = {
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".avi": "video/x-msvideo",
    ".mkv": "video/x-matroska",
    ".webm": "video/webm",
}
LIST_FIELDS = {"timeline": 0}


def looks_like_video(head: bytes, ext: str) -> bool:
    """Container signatures: MP4/MOV 'ftyp' box, AVI RIFF, Matroska/WebM EBML."""
    if ext in (".mp4", ".mov"):
        return head[4:8] in (b"ftyp", b"moov", b"mdat", b"wide", b"free")
    if ext == ".avi":
        return head[:4] == b"RIFF" and head[8:12] == b"AVI "
    return head[:4] == b"\x1a\x45\xdf\xa3"


async def _job(db: Any, job_id: str, fields: dict | None = None) -> dict:
    job = await db.video_jobs.find_one({"_id": parse_object_id(job_id, "Video job")}, fields)
    if not job:
        raise NotFoundError("Video job not found")
    return job


@router.post("/video-jobs", response_model=VideoJobOut, status_code=status.HTTP_202_ACCEPTED, summary="Upload a clip to analyse")
async def create_job(
    request: Request,
    user: CurrentUser,
    db: Db,
    file: Annotated[UploadFile, File()],
    title: Annotated[str | None, Form(max_length=120)] = None,
    required_ppe: Annotated[str, Form(max_length=100, description="Comma-separated: helmet,vest,mask,...")] = "helmet,vest",
    sample_fps: Annotated[float, Form(ge=1, le=15)] = 5,
) -> VideoJobOut:
    items = [p.strip() for p in required_ppe.split(",") if p.strip()]
    if not items or any(p not in PPE_ITEMS for p in items):
        raise FieldValidationError("required_ppe", f"Choose one or more of: {', '.join(PPE_ITEMS)}")
    key, size = await save_upload(file, "video_jobs", VIDEO_EXTENSIONS, get_settings().max_upload_mb)
    ext = Path(key).suffix
    with path_for(key).open("rb") as fh:
        head = fh.read(16)
    if not looks_like_video(head, ext):
        delete_file(key)
        raise AppError("The file content does not look like a video", code="unsupported_file")
    name = (file.filename or "video")[:200]
    doc = {
        "title": (title or "").strip() or Path(name).stem.replace("_", " ").replace("-", " ").strip()[:120] or "Video",
        "filename": name,
        "file_key": key,
        "size": size,
        "status": "queued",
        "progress": 0,
        "required_ppe": list(dict.fromkeys(items)),
        "sample_fps": sample_fps,
        "findings_count": 0,
        "created_by": user["_id"],
        "created_by_name": user.get("name"),
        "created_at": datetime.now(UTC),
    }
    doc["_id"] = (await db.video_jobs.insert_one(doc)).inserted_id
    await audit_service.record(
        db, action="video_job.create", entity_type="video_job", entity_id=str(doc["_id"]), actor=user, ip=client_ip(request)
    )
    await jobs.enqueue("analyze_video", str(doc["_id"]))
    return VideoJobOut.model_validate(await _job(db, str(doc["_id"]), LIST_FIELDS))


@router.get("/video-jobs", response_model=list[VideoJobOut], summary="Recent video analyses")
async def list_jobs(user: CurrentUser, db: Db) -> list[VideoJobOut]:
    cursor = db.video_jobs.find({}, LIST_FIELDS).sort("created_at", -1).limit(50)
    return [VideoJobOut.model_validate(d) async for d in cursor]


@router.get("/video-jobs/{job_id}", response_model=VideoJobOut, summary="One analysis (poll while running)")
async def get_job(job_id: str, user: CurrentUser, db: Db) -> VideoJobOut:
    return VideoJobOut.model_validate(await _job(db, job_id, LIST_FIELDS))


@router.get("/video-jobs/{job_id}/timeline", response_model=Timeline, summary="People and violation boxes per second")
async def timeline(job_id: str, user: CurrentUser, db: Db) -> Timeline:
    job = await _job(db, job_id, {"timeline": 1, "status": 1})
    if not job.get("timeline"):
        raise ConflictError("The timeline is ready when the analysis has finished")
    return Timeline.model_validate(job["timeline"])


@router.get("/video-jobs/{job_id}/findings", response_model=list[VideoFindingOut], summary="Alerts found in the clip, in order")
async def findings(job_id: str, user: CurrentUser, db: Db) -> list[VideoFindingOut]:
    job = await _job(db, job_id, {"_id": 1})
    cursor = db.video_findings.find({"job_id": job["_id"]}).sort("t_start", 1)
    return [VideoFindingOut.model_validate(f) async for f in cursor]


@router.post("/video-jobs/{job_id}/cancel", response_model=VideoJobOut, summary="Stop an analysis")
async def cancel(job_id: str, user: CurrentUser, db: Db) -> VideoJobOut:
    job = await _job(db, job_id, LIST_FIELDS)
    if job["status"] not in ("queued", "running"):
        raise ConflictError("Only a queued or running analysis can be stopped")
    await db.video_jobs.update_one({"_id": job["_id"]}, {"$set": {"cancel_requested": True}})
    return VideoJobOut.model_validate(await _job(db, job_id, LIST_FIELDS))


@router.delete("/video-jobs/{job_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete an analysis and its files")
async def delete_job(job_id: str, request: Request, user: CurrentUser, db: Db) -> Response:
    job = await _job(db, job_id, LIST_FIELDS)
    if job["created_by"] != user["_id"] and user["role"] not in (Role.ADMIN.value, Role.MANAGER.value):
        raise ForbiddenError("Only the uploader, a manager or an admin can delete this")
    if job["status"] == "running":
        raise ConflictError("Stop the analysis before deleting it")
    async for f in db.video_findings.find({"job_id": job["_id"]}, {"snapshot_key": 1}):
        delete_file(f["snapshot_key"])
    await db.video_findings.delete_many({"job_id": job["_id"]})
    delete_file(job["file_key"])
    await db.video_jobs.delete_one({"_id": job["_id"]})
    await audit_service.record(
        db, action="video_job.delete", entity_type="video_job", entity_id=job_id, actor=user, ip=client_ip(request)
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _file(key: str, media_type: str, missing: str) -> FileResponse:
    path = path_for(key)
    if not path.is_file():
        raise NotFoundError(missing)
    return FileResponse(
        path, media_type=media_type, headers={"Cache-Control": "private, max-age=600", "X-Content-Type-Options": "nosniff"}
    )


@router.get("/video-jobs/{job_id}/video", summary="The uploaded clip (token in query, for <video>; supports seeking)")
async def video_file(job_id: str, user: StreamUser, db: Db) -> FileResponse:
    job = await _job(db, job_id, {"file_key": 1})
    return _file(
        job["file_key"], MEDIA.get(Path(job["file_key"]).suffix, "application/octet-stream"), "The video file is missing"
    )


@router.get("/video-findings/{finding_id}/snapshot", summary="Annotated frame for a finding (token in query)")
async def finding_snapshot(finding_id: str, user: StreamUser, db: Db) -> FileResponse:
    f = await db.video_findings.find_one({"_id": parse_object_id(finding_id, "Finding")}, {"snapshot_key": 1})
    if not f:
        raise NotFoundError("Finding not found")
    return _file(f["snapshot_key"], "image/jpeg", "The snapshot is missing")
