"""User administration (admin only)."""

from typing import Annotated

from fastapi import APIRouter, Query, Request, status

from app.api.deps import AdminUser, Db
from app.core.rate_limit import client_ip
from app.models.common import Page, PageParams, parse_object_id
from app.models.user import Role, UserCreate, UserOut, UserUpdate
from app.services import audit_service, user_service
from app.services.auth_service import revoke_all

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=Page[UserOut], summary="List users")
async def list_users(
    admin: AdminUser,
    db: Db,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    role: Role | None = None,
    is_active: bool | None = None,
    q: Annotated[str | None, Query(max_length=100, description="Search name or email")] = None,
    sort: Annotated[str | None, Query(description="Field, prefix - for descending, e.g. -created_at")] = None,
) -> Page[UserOut]:
    params = PageParams(page=page, page_size=page_size)
    items, total = await user_service.list_users(db, params, role=role, q=q, is_active=is_active, sort=sort)
    return Page[UserOut](items=[UserOut.model_validate(u) for u in items], total=total, page=page, page_size=page_size)


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED, summary="Create a user")
async def create_user(body: UserCreate, request: Request, admin: AdminUser, db: Db) -> UserOut:
    user = await user_service.create_user(db, body)
    await audit_service.record(
        db,
        action="user.create",
        entity_type="user",
        entity_id=str(user["_id"]),
        actor=admin,
        changes={"after": user_service.public_fields(user)},
        ip=client_ip(request),
    )
    return UserOut.model_validate(user)


@router.get("/{user_id}", response_model=UserOut, summary="Get a user")
async def get_user(user_id: str, admin: AdminUser, db: Db) -> UserOut:
    return UserOut.model_validate(await user_service.get_by_id(db, parse_object_id(user_id, "User")))


@router.patch("/{user_id}", response_model=UserOut, summary="Edit a user")
async def update_user(user_id: str, body: UserUpdate, request: Request, admin: AdminUser, db: Db) -> UserOut:
    oid = parse_object_id(user_id, "User")
    before, after = await user_service.update_user(db, oid, body, acting_user_id=admin["_id"])
    if body.password:
        await revoke_all(user_id)
    if before != after:
        await audit_service.record(
            db,
            action="user.update",
            entity_type="user",
            entity_id=user_id,
            actor=admin,
            changes={
                "before": user_service.public_fields(before),
                "after": user_service.public_fields(after),
                "password_changed": bool(body.password),
            },
            ip=client_ip(request),
        )
    return UserOut.model_validate(after)


@router.delete("/{user_id}", response_model=UserOut, summary="Deactivate a user (soft delete)")
async def deactivate_user(user_id: str, request: Request, admin: AdminUser, db: Db) -> UserOut:
    oid = parse_object_id(user_id, "User")
    user = await user_service.deactivate_user(db, oid, acting_user_id=admin["_id"])
    await revoke_all(user_id)
    await audit_service.record(
        db, action="user.deactivate", entity_type="user", entity_id=user_id, actor=admin, ip=client_ip(request)
    )
    return UserOut.model_validate(user)
