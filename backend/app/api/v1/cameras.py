"""Cameras: CRUD (admin), video upload, live status, snapshot and MJPEG stream."""

import asyncio
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, File, Request, Response, UploadFile, status
from fastapi.responses import StreamingResponse

from app.api.deps import AdminUser, CurrentUser, Db, StreamUser
from app.core.errors import NotFoundError
from app.core.rate_limit import client_ip
from app.core.redis import get_redis_bytes
from app.ml.keys import frame_key, snapshot_key
from app.models.camera import CameraCreate, CameraOut, CameraUpdate, UploadOut
from app.models.common import parse_object_id
from app.services import audit_service, camera_service, storage

router = APIRouter(prefix="/cameras", tags=["cameras"])

BOUNDARY = "frame"


@router.get("", response_model=list[CameraOut], summary="List cameras with live status")
async def list_cameras(user: CurrentUser, db: Db) -> list[CameraOut]:
    return [CameraOut.model_validate(c) for c in await camera_service.list_cameras(db)]


@router.post("/upload", response_model=UploadOut, status_code=status.HTTP_201_CREATED, summary="Upload a video file")
async def upload_video(admin: AdminUser, file: Annotated[UploadFile, File(description="Video file")]) -> UploadOut:
    key, size = await storage.save_video(file)
    return UploadOut(source_uri=key, filename=file.filename or "video", size_bytes=size)


@router.post("", response_model=CameraOut, status_code=status.HTTP_201_CREATED, summary="Add a camera")
async def create_camera(body: CameraCreate, request: Request, admin: AdminUser, db: Db) -> CameraOut:
    cam = await camera_service.create_camera(db, body, created_by=admin["_id"])
    await audit_service.record(
        db,
        action="camera.create",
        entity_type="camera",
        entity_id=str(cam["_id"]),
        actor=admin,
        changes={"after": camera_service.public_fields(cam)},
        ip=client_ip(request),
    )
    return CameraOut.model_validate(await camera_service.to_out(db, cam))


@router.get("/{camera_id}", response_model=CameraOut, summary="Get a camera")
async def get_camera(camera_id: str, user: CurrentUser, db: Db) -> CameraOut:
    cam = await camera_service.get_camera(db, parse_object_id(camera_id, "Camera"))
    return CameraOut.model_validate(await camera_service.to_out(db, cam))


@router.patch("/{camera_id}", response_model=CameraOut, summary="Edit, enable or disable a camera")
async def update_camera(camera_id: str, body: CameraUpdate, request: Request, admin: AdminUser, db: Db) -> CameraOut:
    before, after = await camera_service.update_camera(db, parse_object_id(camera_id, "Camera"), body)
    if before != after:
        await audit_service.record(
            db,
            action="camera.update",
            entity_type="camera",
            entity_id=camera_id,
            actor=admin,
            changes={"before": camera_service.public_fields(before), "after": camera_service.public_fields(after)},
            ip=client_ip(request),
        )
    return CameraOut.model_validate(await camera_service.to_out(db, after))


@router.delete("/{camera_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a camera and its zones")
async def delete_camera(camera_id: str, request: Request, admin: AdminUser, db: Db) -> Response:
    cam = await camera_service.delete_camera(db, parse_object_id(camera_id, "Camera"))
    await audit_service.record(
        db,
        action="camera.delete",
        entity_type="camera",
        entity_id=camera_id,
        actor=admin,
        changes={"before": camera_service.public_fields(cam)},
        ip=client_ip(request),
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{camera_id}/snapshot",
    summary="Latest frame without overlays (JPEG), used to draw zones",
    responses={200: {"content": {"image/jpeg": {}}}},
)
async def snapshot(camera_id: str, user: StreamUser, db: Db) -> Response:
    cam = await camera_service.get_camera(db, parse_object_id(camera_id, "Camera"))
    data = await get_redis_bytes().get(snapshot_key(str(cam["_id"])))
    if not data:
        raise NotFoundError("No picture from this camera yet. Make sure it is turned on and connected.")
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


async def _mjpeg(request: Request, camera_id: str, fps: int) -> AsyncIterator[bytes]:
    """Multipart JPEG stream: the browser shows each part as the next video frame."""
    redis = get_redis_bytes()
    interval = 1 / max(fps, 1)
    last: bytes | None = None
    waited = 0.0
    while not await request.is_disconnected():
        frame = await redis.get(frame_key(camera_id))
        if frame is None:
            waited += interval
            if waited > 15:  # camera went away; let the client show its offline state
                return
        elif frame is not last:
            waited = 0.0
            last = frame
            yield (
                b"--" + BOUNDARY.encode() + b"\r\nContent-Type: image/jpeg\r\n"
                b"Content-Length: " + str(len(frame)).encode() + b"\r\n\r\n" + frame + b"\r\n"
            )
        await asyncio.sleep(interval)


@router.get("/{camera_id}/stream", summary="Live annotated video (MJPEG). Pass ?token=<access token>.")
async def stream(camera_id: str, request: Request, user: StreamUser, db: Db) -> StreamingResponse:
    cam = await camera_service.get_camera(db, parse_object_id(camera_id, "Camera"))
    return StreamingResponse(
        _mjpeg(request, str(cam["_id"]), cam.get("fps_target", 5)),
        media_type=f"multipart/x-mixed-replace; boundary={BOUNDARY}",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
