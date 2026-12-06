"""Camera data access, status lookup and change notifications."""

import re
from datetime import UTC, datetime
from typing import Any

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase

from app.core.errors import FieldValidationError, NotFoundError
from app.core.redis import get_redis
from app.ml.keys import CONTROL_CHANNEL, status_key
from app.models.camera import CameraCreate, CameraStatus, CameraUpdate, SourceType, _check_source
from app.services import storage

_CREDENTIALS = re.compile(r"(?P<scheme>[a-z]+://)[^/@\s]+@", re.IGNORECASE)


def mask_source(source_type: str, uri: str) -> str:
    """Hide user:password in stream URLs; show uploaded files by a friendly label."""
    if source_type == SourceType.FILE:
        return "Uploaded video"
    if source_type == SourceType.DEVICE:
        return f"Webcam {uri}"
    return _CREDENTIALS.sub(r"\g<scheme>***@", uri)


async def notify_worker(event: str, camera_id: str) -> None:
    """Tell the vision worker to reload now instead of on its next poll."""
    await get_redis().publish(CONTROL_CHANNEL, f"{event}:{camera_id}")


async def get_status(camera_id: str, enabled: bool) -> CameraStatus:
    if not enabled:
        return CameraStatus(state="disabled")
    raw = await get_redis().hgetall(status_key(camera_id))
    if not raw:
        return CameraStatus(state="offline", message="Vision worker has not reported yet")
    return CameraStatus.model_validate(
        {
            "state": raw.get("state", "offline"),
            "fps": float(raw.get("fps", 0) or 0),
            "last_frame_at": raw.get("last_frame_at") or None,
            "message": raw.get("message") or None,
            "model": raw.get("model") or None,
            "people": int(raw.get("people", 0) or 0),
        }
    )


async def to_out(db: AsyncDatabase, cam: dict[str, Any]) -> dict[str, Any]:
    cid = str(cam["_id"])
    return {
        **cam,
        "source_display": mask_source(cam["source_type"], cam["source_uri"]),
        "zone_count": await db.zones.count_documents({"camera_id": cam["_id"]}),
        "status": await get_status(cid, cam.get("enabled", True)),
    }


async def list_cameras(db: AsyncDatabase) -> list[dict[str, Any]]:
    cams = await db.cameras.find().sort([("is_demo", -1), ("name", 1)]).to_list(length=500)
    return [await to_out(db, c) for c in cams]


async def get_camera(db: AsyncDatabase, camera_id: ObjectId) -> dict[str, Any]:
    cam = await db.cameras.find_one({"_id": camera_id})
    if not cam:
        raise NotFoundError("Camera not found")
    return cam


async def create_camera(db: AsyncDatabase, data: CameraCreate, *, created_by: ObjectId | None, is_demo: bool = False) -> dict:
    now = datetime.now(UTC)
    doc = {
        **data.model_dump(mode="json"),
        "is_demo": is_demo,
        "created_by": created_by,
        "created_at": now,
        "updated_at": now,
    }
    result = await db.cameras.insert_one(doc)
    doc["_id"] = result.inserted_id
    await notify_worker("camera_changed", str(doc["_id"]))
    return doc


async def update_camera(db: AsyncDatabase, camera_id: ObjectId, data: CameraUpdate) -> tuple[dict, dict]:
    before = await get_camera(db, camera_id)
    changes = data.model_dump(exclude_unset=True, exclude_none=True, mode="json")
    if not changes:
        return before, before
    # Re-validate the source when either half of it changes.
    source_type = SourceType(changes.get("source_type", before["source_type"]))
    if "source_type" in changes or "source_uri" in changes:
        try:
            changes["source_uri"] = _check_source(source_type, changes.get("source_uri", before["source_uri"]))
        except ValueError as exc:
            raise FieldValidationError("source_uri", str(exc)) from exc
    changes["updated_at"] = datetime.now(UTC)
    after = await db.cameras.find_one_and_update({"_id": camera_id}, {"$set": changes}, return_document=ReturnDocument.AFTER)
    # Replacing an uploaded video: remove the old file.
    if before["source_type"] == SourceType.FILE and before["source_uri"] != after["source_uri"]:
        storage.delete(before["source_uri"])
    await notify_worker("camera_changed", str(camera_id))
    return before, after


async def delete_camera(db: AsyncDatabase, camera_id: ObjectId) -> dict:
    cam = await get_camera(db, camera_id)
    await db.cameras.delete_one({"_id": camera_id})
    await db.zones.delete_many({"camera_id": camera_id})
    if cam["source_type"] == SourceType.FILE:
        storage.delete(cam["source_uri"])
    await notify_worker("camera_deleted", str(camera_id))
    return cam


def public_fields(cam: dict[str, Any]) -> dict[str, Any]:
    out = {k: cam.get(k) for k in ("name", "location", "source_type", "fps_target", "enabled")}
    out["source"] = mask_source(cam["source_type"], cam["source_uri"])
    return out
