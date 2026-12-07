"""User data access and business rules (no HTTP concerns here)."""

import re
from datetime import UTC, datetime
from typing import Any

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.core.security import hash_password
from app.models.common import PageParams, parse_sort
from app.models.user import NotificationPrefs, Role, UserCreate, UserUpdate

SORTABLE = {"created_at", "name", "email", "role", "last_login_at"}


async def get_by_email(db: AsyncDatabase, email: str) -> dict[str, Any] | None:
    return await db.users.find_one({"email": email.lower()})


async def get_by_id(db: AsyncDatabase, user_id: ObjectId) -> dict[str, Any]:
    user = await db.users.find_one({"_id": user_id})
    if not user:
        raise NotFoundError("User not found")
    return user


async def create_user(db: AsyncDatabase, data: UserCreate) -> dict[str, Any]:
    doc = {
        "email": data.email.lower(),
        "name": data.name,
        "role": data.role.value,
        "password_hash": hash_password(data.password),
        "is_active": True,
        "notification_prefs": NotificationPrefs().model_dump(),
        "tour_completed": False,
        "last_login_at": None,
        "created_at": datetime.now(UTC),
    }
    try:
        result = await db.users.insert_one(doc)
    except DuplicateKeyError as exc:
        raise ConflictError("A user with this email already exists") from exc
    doc["_id"] = result.inserted_id
    return doc


async def list_users(
    db: AsyncDatabase,
    page: PageParams,
    *,
    role: Role | None = None,
    q: str | None = None,
    is_active: bool | None = None,
    sort: str | None = None,
) -> tuple[list[dict[str, Any]], int]:
    query: dict[str, Any] = {}
    if role:
        query["role"] = role.value
    if is_active is not None:
        query["is_active"] = is_active
    if q:
        # Escape user input so it is matched literally, not as a regex.
        pattern = re.escape(q.strip())
        query["$or"] = [
            {"name": {"$regex": pattern, "$options": "i"}},
            {"email": {"$regex": pattern, "$options": "i"}},
        ]
    total = await db.users.count_documents(query)
    cursor = db.users.find(query).sort(parse_sort(sort, SORTABLE, "-created_at")).skip(page.skip).limit(page.page_size)
    return await cursor.to_list(length=page.page_size), total


async def _active_admin_count(db: AsyncDatabase) -> int:
    return await db.users.count_documents({"role": Role.ADMIN.value, "is_active": True})


async def update_user(
    db: AsyncDatabase, user_id: ObjectId, data: UserUpdate, *, acting_user_id: ObjectId
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Apply an admin edit. Returns (before, after) for the audit log."""
    before = await get_by_id(db, user_id)
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    if not changes:
        return before, before

    demoting = "role" in changes and changes["role"] != Role.ADMIN and before["role"] == Role.ADMIN
    deactivating = changes.get("is_active") is False and before["is_active"]
    if user_id == acting_user_id and (demoting or deactivating):
        raise ForbiddenError("You cannot remove your own admin access")
    if before["role"] == Role.ADMIN and (demoting or deactivating) and await _active_admin_count(db) <= 1:
        raise ConflictError("At least one active admin is required")

    update: dict[str, Any] = {}
    for key, value in changes.items():
        if key == "password":
            update["password_hash"] = hash_password(value)
        elif key == "role":
            update["role"] = Role(value).value
        else:
            update[key] = value

    after = await db.users.find_one_and_update({"_id": user_id}, {"$set": update}, return_document=ReturnDocument.AFTER)
    return before, after


async def update_me(db: AsyncDatabase, user_id: ObjectId, changes: dict[str, Any]) -> dict[str, Any]:
    if not changes:
        return await get_by_id(db, user_id)
    return await db.users.find_one_and_update({"_id": user_id}, {"$set": changes}, return_document=ReturnDocument.AFTER)


async def deactivate_user(db: AsyncDatabase, user_id: ObjectId, *, acting_user_id: ObjectId) -> dict[str, Any]:
    """Soft delete: keeps the record so audit history and incident links stay valid."""
    _, after = await update_user(db, user_id, UserUpdate(is_active=False), acting_user_id=acting_user_id)
    return after


async def set_password(db: AsyncDatabase, user_id: ObjectId, password: str) -> None:
    await db.users.update_one({"_id": user_id}, {"$set": {"password_hash": hash_password(password)}})


async def touch_login(db: AsyncDatabase, user_id: ObjectId) -> None:
    await db.users.update_one({"_id": user_id}, {"$set": {"last_login_at": datetime.now(UTC)}})


def public_fields(user: dict[str, Any]) -> dict[str, Any]:
    """Fields safe to put in the audit log (never the password hash)."""
    return {k: v for k, v in user.items() if k in {"name", "role", "is_active", "email"}}
