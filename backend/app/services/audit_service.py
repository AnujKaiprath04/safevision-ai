"""Write audit entries: who did what, to which entity, and when."""

from datetime import UTC, datetime
from typing import Any

from pymongo.asynchronous.database import AsyncDatabase

from app.core.logging import get_logger

log = get_logger(__name__)


async def record(
    db: AsyncDatabase,
    *,
    action: str,
    entity_type: str,
    entity_id: str | None = None,
    actor: dict[str, Any] | None = None,
    changes: dict[str, Any] | None = None,
    ip: str | None = None,
) -> None:
    doc = {
        "actor_id": actor["_id"] if actor else None,
        "actor_email": actor["email"] if actor else None,
        "action": action,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "changes": changes,
        "ip": ip,
        "ts": datetime.now(UTC),
    }
    await db.audit_logs.insert_one(doc)
    log.info("audit", action=action, entity_type=entity_type, entity_id=entity_id)
