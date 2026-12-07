"""Audit log schema (collection: `audit_logs`). The viewer page ships in Phase 6;
entries are written from Phase 1 so the history is complete."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.common import PyObjectId


class AuditLogOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: PyObjectId = Field(validation_alias="_id")
    actor_id: PyObjectId | None
    actor_email: str | None
    action: str
    entity_type: str
    entity_id: str | None
    changes: dict[str, Any] | None = None
    ip: str | None = None
    ts: datetime
