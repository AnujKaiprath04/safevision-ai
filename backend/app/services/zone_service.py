"""Zone data access. Every change pings the vision worker so overlays update live."""

from datetime import UTC, datetime
from typing import Any

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase

from app.core.errors import NotFoundError
from app.models.zone import ZoneCreate, ZoneUpdate
from app.services.camera_service import get_camera, notify_worker


async def list_zones(db: AsyncDatabase, camera_id: ObjectId) -> list[dict[str, Any]]:
    await get_camera(db, camera_id)
    return await db.zones.find({"camera_id": camera_id}).sort("created_at", 1).to_list(length=200)


async def get_zone(db: AsyncDatabase, zone_id: ObjectId) -> dict[str, Any]:
    zone = await db.zones.find_one({"_id": zone_id})
    if not zone:
        raise NotFoundError("Zone not found")
    return zone


async def create_zone(db: AsyncDatabase, camera_id: ObjectId, data: ZoneCreate) -> dict[str, Any]:
    await get_camera(db, camera_id)
    now = datetime.now(UTC)
    doc = {**data.model_dump(mode="json"), "camera_id": camera_id, "created_at": now, "updated_at": now}
    result = await db.zones.insert_one(doc)
    doc["_id"] = result.inserted_id
    await notify_worker("zones_changed", str(camera_id))
    return doc


async def update_zone(db: AsyncDatabase, zone_id: ObjectId, data: ZoneUpdate) -> tuple[dict, dict]:
    before = await get_zone(db, zone_id)
    changes = data.model_dump(exclude_unset=True, exclude_none=True, mode="json")
    if not changes:
        return before, before
    changes["updated_at"] = datetime.now(UTC)
    after = await db.zones.find_one_and_update({"_id": zone_id}, {"$set": changes}, return_document=ReturnDocument.AFTER)
    await notify_worker("zones_changed", str(before["camera_id"]))
    return before, after


async def delete_zone(db: AsyncDatabase, zone_id: ObjectId) -> dict:
    zone = await get_zone(db, zone_id)
    await db.zones.delete_one({"_id": zone_id})
    await notify_worker("zones_changed", str(zone["camera_id"]))
    return zone
