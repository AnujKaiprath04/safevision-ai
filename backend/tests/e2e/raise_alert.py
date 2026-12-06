"""Raise one real alert for the Playwright end-to-end test (not a pytest test).

    python -m tests.e2e.raise_alert            # prints the new incident id

Runs the production path from the rule engine onwards: ten frames of a person without a helmet, standing
in the demo camera's PPE zone, go through RuleEngine; the alert it raises is written by IncidentWriter,
which stores the incident and publishes it on Redis, and the API pushes it to signed-in browsers over the
WebSocket. Only the detector is replaced (by fixed detections), because CI has no camera.
"""

from __future__ import annotations

from datetime import UTC, datetime

import numpy as np
from pymongo import MongoClient
from redis import Redis

from app.core.config import get_settings
from app.ml.detector import Detection
from app.ml.incidents import IncidentWriter
from app.ml.rules import RuleEngine, RuleSettings
from app.ml.runner import assign_zones


def main() -> str:
    s = get_settings()
    db = MongoClient(s.mongo_uri, tz_aware=True)[s.mongo_db]
    redis = Redis.from_url(s.redis_url)
    camera = db.cameras.find_one({"is_demo": True, "demo_data": {"$ne": True}})
    if camera is None:
        raise SystemExit("No demo camera. Run python -m app.scripts.seed first.")
    zone = db.zones.find_one({"camera_id": camera["_id"], "zone_type": "ppe_required"})
    xs = [p[0] for p in zone["polygon"]]
    ys = [p[1] for p in zone["polygon"]]
    cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
    person = (cx - 0.05, cy - 0.3, cx + 0.05, cy)  # feet at the zone's centre
    head = (cx - 0.03, cy - 0.3, cx + 0.03, cy - 0.24)

    engine = RuleEngine(RuleSettings(window=10, min_hits=6, min_confidence=0.45))
    writer = IncidentWriter(redis, db, model_path=None, heatmaps=False)
    frame = np.full((540, 960, 3), 90, np.uint8)
    for n in range(10):
        dets = [Detection("Person", 0.9, person, track_id=1), Detection("no_helmet", 0.82, head, track_id=2)]
        assign_zones(dets, [zone])
        alerts, _ = engine.update(n / 5, dets, [zone])
        for a in alerts:
            incident_id = writer.create(a, str(camera["_id"]), camera["name"], frame, datetime.now(UTC), "e2e-fixed-detections")
            print(incident_id)
            return incident_id
    raise SystemExit("The rule engine raised no alert")


if __name__ == "__main__":
    main()
