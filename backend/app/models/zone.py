"""Zone schemas (collection: `zones`).

A zone is a polygon drawn on a camera's view, in normalised 0..1 coordinates.
* restricted    - nobody should enter (e.g. under a crane, near a press)
* ppe_required  - people inside must wear the listed equipment
Criticality (1 low to 5 critical) feeds the risk score in Phase 3.
"""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.ml.geometry import is_simple_polygon, polygon_area
from app.models.common import PyObjectId


class ZoneType(StrEnum):
    RESTRICTED = "restricted"
    PPE_REQUIRED = "ppe_required"


class PPEItem(StrEnum):
    HELMET = "helmet"
    VEST = "vest"
    GLOVES = "gloves"
    BOOTS = "boots"
    GOGGLES = "goggles"
    MASK = "mask"


Polygon = list[tuple[float, float]]


def _validate_polygon(points: Polygon) -> Polygon:
    if len(points) < 3:
        raise ValueError("A zone needs at least 3 points")
    if len(points) > 50:
        raise ValueError("A zone can have at most 50 points")
    for x, y in points:
        if not (0 <= x <= 1 and 0 <= y <= 1):
            raise ValueError("Points must be inside the camera view")
    if not is_simple_polygon(points):
        raise ValueError("The zone outline crosses itself")
    if polygon_area(points) < 0.0005:
        raise ValueError("The zone is too small")
    return [(round(x, 4), round(y, 4)) for x, y in points]


class ZoneCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    polygon: Polygon
    zone_type: ZoneType = ZoneType.PPE_REQUIRED
    criticality: int = Field(3, ge=1, le=5)
    required_ppe: list[PPEItem] = Field(default_factory=lambda: [PPEItem.HELMET, PPEItem.VEST])
    active: bool = True

    _poly = field_validator("polygon")(_validate_polygon)

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name cannot be blank")
        return v

    @field_validator("required_ppe")
    @classmethod
    def _dedupe(cls, v: list[PPEItem]) -> list[PPEItem]:
        return list(dict.fromkeys(v))


class ZoneUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=60)
    polygon: Polygon | None = None
    zone_type: ZoneType | None = None
    criticality: int | None = Field(None, ge=1, le=5)
    required_ppe: list[PPEItem] | None = None
    active: bool | None = None

    @field_validator("polygon")
    @classmethod
    def _poly(cls, v: Polygon | None) -> Polygon | None:
        return _validate_polygon(v) if v is not None else v


class ZoneOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: PyObjectId = Field(validation_alias="_id")
    camera_id: PyObjectId
    name: str
    polygon: Polygon
    zone_type: ZoneType
    criticality: int
    required_ppe: list[PPEItem]
    active: bool
    created_at: datetime
    updated_at: datetime
