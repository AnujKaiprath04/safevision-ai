"""Redis keys shared by the API and the vision worker (one place, so they never drift)."""

# Latest annotated JPEG for the live stream (bytes, short TTL).
FRAME_KEY = "cam:{camera_id}:frame"
# Latest raw JPEG (no boxes) used as the background for drawing zones.
SNAPSHOT_KEY = "cam:{camera_id}:snapshot"
# Status hash: state, fps, last_frame_at, message, model, people.
STATUS_KEY = "cam:{camera_id}:status"
# Channel the API publishes to when cameras or zones change, so the worker reloads at once.
CONTROL_CHANNEL = "vision:control"

FRAME_TTL_SECONDS = 5
SNAPSHOT_TTL_SECONDS = 3600
STATUS_TTL_SECONDS = 10


def frame_key(camera_id: str) -> str:
    return FRAME_KEY.format(camera_id=camera_id)


def snapshot_key(camera_id: str) -> str:
    return SNAPSHOT_KEY.format(camera_id=camera_id)


def status_key(camera_id: str) -> str:
    return STATUS_KEY.format(camera_id=camera_id)
