"""Shared Pydantic types: ObjectId handling, pagination envelope."""

from typing import Annotated, Any, Generic, TypeVar

from bson import ObjectId
from bson.errors import InvalidId
from pydantic import BaseModel, BeforeValidator, Field

from app.core.errors import NotFoundError


def _oid_to_str(v: Any) -> str:
    return str(v) if isinstance(v, ObjectId) else v


# A Mongo ObjectId rendered as a string in API responses.
PyObjectId = Annotated[str, BeforeValidator(_oid_to_str)]


def parse_object_id(value: str, what: str = "Resource") -> ObjectId:
    """Convert a path parameter to ObjectId, or 404 if it is malformed."""
    try:
        return ObjectId(value)
    except (InvalidId, TypeError) as exc:
        raise NotFoundError(f"{what} not found") from exc


T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    """Standard envelope for every list endpoint."""

    items: list[T]
    total: int
    page: int
    page_size: int


class PageParams(BaseModel):
    page: int = Field(1, ge=1)
    page_size: int = Field(20, ge=1, le=100)

    @property
    def skip(self) -> int:
        return (self.page - 1) * self.page_size


def parse_sort(sort: str | None, allowed: set[str], default: str) -> list[tuple[str, int]]:
    """`-created_at` -> [("created_at", -1)]. Unknown fields fall back to default."""
    value = sort or default
    field = value.lstrip("-")
    if field not in allowed:
        value, field = default, default.lstrip("-")
    return [(field, -1 if value.startswith("-") else 1)]
