"""MongoDB connection (PyMongo async API) and index creation.

Indexes are declared in one place so they are created on startup and can be
explained together. Later phases add their collections here.
"""

from pymongo import ASCENDING, DESCENDING, AsyncMongoClient, IndexModel
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import get_settings
from app.core.logging import get_logger

log = get_logger(__name__)

_client: AsyncMongoClient | None = None


def get_client() -> AsyncMongoClient:
    global _client
    if _client is None:
        s = get_settings()
        _client = AsyncMongoClient(s.mongo_uri, tz_aware=True, serverSelectionTimeoutMS=5000)
    return _client


def get_db() -> AsyncDatabase:
    return get_client()[get_settings().mongo_db]


async def close_client() -> None:
    global _client
    if _client is not None:
        await _client.close()
        _client = None


INDEXES: dict[str, list[IndexModel]] = {
    "users": [
        IndexModel([("email", ASCENDING)], unique=True, name="email_unique"),
        IndexModel([("role", ASCENDING)], name="role"),
    ],
    "cameras": [
        IndexModel([("status", ASCENDING)], name="status"),
        IndexModel([("name", ASCENDING)], name="name"),
    ],
    "zones": [
        IndexModel([("camera_id", ASCENDING)], name="camera_id"),
        IndexModel([("camera_id", ASCENDING), ("active", ASCENDING)], name="camera_active"),
    ],
    "detections": [
        IndexModel([("camera_id", ASCENDING), ("frame_ts", DESCENDING)], name="camera_ts"),
        # TTL: raw detections expire after DETECTION_TTL_DAYS; incidents (Phase 3) are kept.
        IndexModel([("frame_ts", ASCENDING)], name="ttl_frame_ts", expireAfterSeconds=7 * 24 * 3600),
    ],
    "incidents": [
        IndexModel([("status", ASCENDING), ("detected_at", DESCENDING)], name="status_ts"),
        IndexModel([("camera_id", ASCENDING), ("detected_at", DESCENDING)], name="camera_ts"),
        IndexModel([("camera_id", ASCENDING), ("violation", ASCENDING), ("created_at", DESCENDING)], name="repeat_lookup"),
        IndexModel([("severity", ASCENDING), ("detected_at", DESCENDING)], name="severity_ts"),
        IndexModel([("detected_at", DESCENDING)], name="ts_desc"),
        # Phase 5: the indexer looks for incidents not yet (re)indexed into the Copilot store.
        IndexModel([("indexed_at", ASCENDING)], name="indexed_at"),
    ],
    # 15-minute person-frame counts per zone (Phase 4 compliance %). Small, kept indefinitely.
    "compliance": [
        IndexModel(
            [("camera_id", ASCENDING), ("zone_id", ASCENDING), ("bucket", ASCENDING)], unique=True, name="cam_zone_bucket"
        ),
        IndexModel([("bucket", ASCENDING)], name="bucket"),
    ],
    # Phase 5: Copilot knowledge documents, chat history and generated reports.
    "documents": [IndexModel([("created_at", DESCENDING)], name="created_desc")],
    "copilot_sessions": [IndexModel([("user_id", ASCENDING), ("updated_at", DESCENDING)], name="user_updated")],
    "reports": [IndexModel([("created_at", DESCENDING)], name="created_desc")],
    # Phase 9: shift handover summaries. One scheduled summary per shift, however often beat runs.
    "handovers": [
        IndexModel([("shift_start", DESCENDING), ("created_at", DESCENDING)], name="shift_desc"),
        IndexModel(
            [("shift_start", ASCENDING)],
            unique=True,
            partialFilterExpression={"source": "schedule"},
            name="one_scheduled_per_shift",
        ),
    ],
    # Phase 6: runtime settings (one document) and offline video analysis.
    "video_jobs": [IndexModel([("created_at", DESCENDING)], name="created_desc")],
    "video_findings": [IndexModel([("job_id", ASCENDING), ("t_start", ASCENDING)], name="job_t")],
    "feedback": [IndexModel([("incident_id", ASCENDING)], name="incident")],
    "audit_logs": [
        IndexModel([("ts", DESCENDING)], name="ts_desc"),
        IndexModel([("actor_id", ASCENDING), ("ts", DESCENDING)], name="actor_ts"),
        IndexModel([("entity_type", ASCENDING), ("entity_id", ASCENDING)], name="entity"),
    ],
}


async def ensure_indexes(db: AsyncDatabase) -> None:
    for collection, models in INDEXES.items():
        await db[collection].create_indexes(models)
    log.info("mongo_indexes_ready", collections=list(INDEXES))
