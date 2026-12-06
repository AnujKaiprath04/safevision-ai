"""Zones drawn on a camera view. Admins edit; everyone can read (the live view draws them)."""

from fastapi import APIRouter, Request, Response, status

from app.api.deps import AdminUser, CurrentUser, Db
from app.core.rate_limit import client_ip
from app.models.common import parse_object_id
from app.models.zone import ZoneCreate, ZoneOut, ZoneUpdate
from app.services import audit_service, zone_service

router = APIRouter(tags=["zones"])


def _audit_fields(z: dict) -> dict:
    return {k: z.get(k) for k in ("name", "zone_type", "criticality", "required_ppe", "active")} | {
        "points": len(z.get("polygon", []))
    }


@router.get("/cameras/{camera_id}/zones", response_model=list[ZoneOut], summary="List a camera's zones")
async def list_zones(camera_id: str, user: CurrentUser, db: Db) -> list[ZoneOut]:
    zones = await zone_service.list_zones(db, parse_object_id(camera_id, "Camera"))
    return [ZoneOut.model_validate(z) for z in zones]


@router.post("/cameras/{camera_id}/zones", response_model=ZoneOut, status_code=status.HTTP_201_CREATED, summary="Draw a new zone")
async def create_zone(camera_id: str, body: ZoneCreate, request: Request, admin: AdminUser, db: Db) -> ZoneOut:
    zone = await zone_service.create_zone(db, parse_object_id(camera_id, "Camera"), body)
    await audit_service.record(
        db,
        action="zone.create",
        entity_type="zone",
        entity_id=str(zone["_id"]),
        actor=admin,
        changes={"after": _audit_fields(zone)},
        ip=client_ip(request),
    )
    return ZoneOut.model_validate(zone)


@router.patch("/zones/{zone_id}", response_model=ZoneOut, summary="Edit a zone")
async def update_zone(zone_id: str, body: ZoneUpdate, request: Request, admin: AdminUser, db: Db) -> ZoneOut:
    before, after = await zone_service.update_zone(db, parse_object_id(zone_id, "Zone"), body)
    if before != after:
        await audit_service.record(
            db,
            action="zone.update",
            entity_type="zone",
            entity_id=zone_id,
            actor=admin,
            changes={"before": _audit_fields(before), "after": _audit_fields(after)},
            ip=client_ip(request),
        )
    return ZoneOut.model_validate(after)


@router.delete("/zones/{zone_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a zone")
async def delete_zone(zone_id: str, request: Request, admin: AdminUser, db: Db) -> Response:
    zone = await zone_service.delete_zone(db, parse_object_id(zone_id, "Zone"))
    await audit_service.record(
        db,
        action="zone.delete",
        entity_type="zone",
        entity_id=zone_id,
        actor=admin,
        changes={"before": _audit_fields(zone)},
        ip=client_ip(request),
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
