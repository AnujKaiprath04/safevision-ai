"""Incidents: worker-side writer, API list/detail/actions/images, WebSocket relay and latency."""

import json
import os
from datetime import UTC, datetime, timedelta

import fakeredis
import numpy as np
import pytest
from bson import ObjectId
from pymongo import MongoClient

from app.core.database import get_db
from app.core.redis import get_redis
from app.core.security import create_access_token
from app.ml.detector import Detection
from app.ml.incidents import IncidentWriter, build_incident, event_payload
from app.ml.keys import ALERT_LATENCY_KEY, INCIDENT_CHANNEL
from app.ml.rules import Alert
from app.ml.xai import attention_lift, evidence_share, overlay
from app.models.user import Role
from app.services.broadcaster import Broadcaster
from app.services.storage import path_for
from tests.conftest import auth_headers

ZONE = {"_id": ObjectId(), "name": "Work area", "zone_type": "ppe_required", "criticality": 4}


def make_alert(violation="no_helmet", conf=0.8, zone=ZONE) -> Alert:
    p = Detection("Person", 0.9, (0.1, 0.2, 0.3, 0.9), track_id=5)
    ev = Detection(violation, conf, (0.15, 0.2, 0.25, 0.3))
    return Alert(
        ("missing_ppe", violation, "z", 5), "missing_ppe", violation, zone, p, ev, conf, 100.0, 101.0, ["step 1", "step 2"]
    )


async def insert_incident(camera_id: ObjectId | None = None, **over) -> dict:
    doc = build_incident(make_alert(), str(camera_id or ObjectId()), "Gate", datetime.now(UTC), "ppe-test", 0)
    doc.update(over)
    await get_db().incidents.insert_one(doc)
    return doc


def test_build_incident_document():
    ts = datetime.now(UTC)
    doc = build_incident(make_alert(), str(ObjectId()), "Gate", ts, "ppe-test", repeats_24h=2)
    assert doc["status"] == "open" and doc["title"] == "No helmet"
    assert doc["zone_name"] == "Work area" and doc["track_id"] == 5
    assert doc["risk"]["score"] == doc["risk_score"] and doc["severity"] == doc["risk"]["severity"]
    assert doc["timings"]["persistence_s"] == 1.0
    assert doc["rule_trace"][:2] == ["step 1", "step 2"] and doc["rule_trace"][-1].startswith("Risk ")
    assert doc["snapshot_key"] == f"incidents/{doc['_id']}/snapshot.jpg"
    payload = json.loads(event_payload(doc))
    assert payload["type"] == "incident.created" and payload["incident"]["id"] == str(doc["_id"])


def next_message(sub) -> dict:
    for _ in range(50):
        msg = sub.get_message(timeout=0.05)
        if msg:
            return msg
    raise AssertionError("no message published")


def test_incident_writer_stores_and_publishes():
    db = MongoClient(os.environ.get("MONGO_URI", "mongodb://localhost:27017"), tz_aware=True)[os.environ["MONGO_DB"]]
    redis = fakeredis.FakeRedis()
    sub = redis.pubsub(ignore_subscribe_messages=True)
    sub.subscribe(INCIDENT_CHANNEL)
    writer = IncidentWriter(redis, db, heatmaps=False)
    cam = str(ObjectId())
    frame = np.zeros((120, 160, 3), np.uint8)
    dets = [Detection("Person", 0.91, (0.1, 0.1, 0.5, 0.9)), Detection("no_helmet", 0.8, (0.2, 0.1, 0.3, 0.2))]
    iid = writer.create(make_alert(), cam, "Gate", frame, datetime.now(UTC), "ppe-test", dets)
    doc = db.incidents.find_one({"_id": ObjectId(iid)})
    assert doc["camera_name"] == "Gate" and path_for(doc["snapshot_key"]).is_file()
    # The clean frame and all detections are kept for retraining from false positives.
    assert path_for(doc["frame_key"]).is_file() and doc["frame_detections"][1]["class_name"] == "no_helmet"
    assert json.loads(next_message(sub)["data"])["incident"]["id"] == iid
    # Repeats feed the next incident's risk.
    assert writer.repeats_24h(cam, "no_helmet") == 1
    writer.seen(iid, datetime.now(UTC).timestamp(), 7)
    assert db.incidents.find_one({"_id": ObjectId(iid)})["sightings"] == 8
    xai = {"method": "EigenCAM", "evidence_share": 0.3, "attention_lift": 4.2, "compute_ms": 10}
    writer._heatmap_done(ObjectId(iid), "incidents/x/heatmap.jpg", xai)
    doc = db.incidents.find_one({"_id": ObjectId(iid)})
    assert doc["xai"]["attention_lift"] == 4.2 and "EigenCAM" in doc["rule_trace"][-1]
    assert json.loads(next_message(sub)["data"])["type"] == "incident.updated"
    db.client.close()


def test_xai_helpers():
    cam = np.zeros((100, 100), np.float32)
    cam[10:30, 10:30] = 1.0
    assert evidence_share(cam, (0.1, 0.1, 0.3, 0.3)) == 1.0
    assert evidence_share(cam, (0.5, 0.5, 0.9, 0.9)) == 0.0
    assert attention_lift(1.0, (0.1, 0.1, 0.3, 0.3)) == 25.0
    out = overlay(np.full((100, 100, 3), 200, np.uint8), cam)
    assert out.shape == (100, 100, 3) and (out[50, 50] == 200).all() and not (out[20, 20] == 200).all()


async def test_list_filters_and_summary(client):
    _, h = await auth_headers(client, Role.OFFICER)
    cam = ObjectId()
    await insert_incident(cam)
    await insert_incident(cam, status="resolved", severity="low")
    await insert_incident(severity="critical", detected_at=datetime.now(UTC) - timedelta(days=2))
    r = await client.get("/api/v1/incidents", headers=h)
    assert r.status_code == 200 and r.json()["total"] == 3
    assert "rule_trace" not in r.json()["items"][0]
    r = await client.get("/api/v1/incidents", headers=h, params={"status": "active", "camera_id": str(cam)})
    assert r.json()["total"] == 1
    r = await client.get("/api/v1/incidents", headers=h, params={"severity": "critical"})
    assert r.json()["total"] == 1
    since = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    r = await client.get("/api/v1/incidents", headers=h, params={"since": since})
    assert r.json()["total"] == 2
    r = await client.get("/api/v1/incidents", headers=h, params={"status": "bogus"})
    assert r.status_code == 422
    s = (await client.get("/api/v1/incidents/summary", headers=h)).json()
    assert s["total"] == 2 and s["by_severity"]["critical"] == 1 and s["today"] == 2


async def test_detail_and_auth(client):
    _, h = await auth_headers(client, Role.OFFICER)
    doc = await insert_incident()
    r = await client.get(f"/api/v1/incidents/{doc['_id']}", headers=h)
    body = r.json()
    assert r.status_code == 200 and body["risk"]["factors"] and body["history"][0]["action"] == "created"
    assert (await client.get(f"/api/v1/incidents/{doc['_id']}")).status_code == 401
    assert (await client.get(f"/api/v1/incidents/{ObjectId()}", headers=h)).status_code == 404
    assert (await client.get("/api/v1/incidents/not-an-id", headers=h)).status_code == 404


async def test_status_flow_and_feedback(client):
    officer, h = await auth_headers(client, Role.OFFICER)
    _, mh = await auth_headers(client, Role.MANAGER)
    doc = await insert_incident()
    url = f"/api/v1/incidents/{doc['_id']}/actions"
    r = await client.post(url, headers=h, json={"action": "acknowledge"})
    assert r.status_code == 200 and r.json()["status"] == "acknowledged"
    r = await client.post(url, headers=h, json={"action": "acknowledge"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "invalid_transition"
    r = await client.post(url, headers=h, json={"action": "false_positive", "note": "  shadow on wall  "})
    assert r.json()["status"] == "false_positive"
    hist = r.json()["history"]
    assert [x["action"] for x in hist] == ["created", "acknowledge", "false_positive"]
    assert hist[-1]["note"] == "shadow on wall" and hist[-1]["by_name"] == officer["name"]
    fb = await get_db().feedback.find_one({"incident_id": doc["_id"]})
    assert fb["violation"] == "no_helmet" and fb["snapshot_key"] == doc["snapshot_key"]
    # Officers cannot reopen; managers can, and the feedback is withdrawn.
    assert (await client.post(url, headers=h, json={"action": "reopen"})).status_code == 403
    r = await client.post(url, headers=mh, json={"action": "reopen"})
    assert r.json()["status"] == "open"
    assert await get_db().feedback.count_documents({"incident_id": doc["_id"]}) == 0
    r = await client.post(url, headers=h, json={"action": "resolve"})
    assert r.json()["status"] == "resolved"
    assert await get_db().audit_logs.count_documents({"entity_type": "incident"}) == 4
    assert (await client.post(url, headers=h, json={"action": "explode"})).status_code == 422


async def test_images_need_token_and_file(client):
    user, _ = await auth_headers(client, Role.OFFICER)
    token, _ = create_access_token(str(user["_id"]), user["role"])
    doc = await insert_incident()
    path = path_for(doc["snapshot_key"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\xff\xd8jpeg")
    base = f"/api/v1/incidents/{doc['_id']}/image"
    r = await client.get(f"{base}/snapshot", params={"token": token})
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert (await client.get(f"{base}/snapshot")).status_code == 401
    r = await client.get(f"{base}/heatmap", params={"token": token})
    assert r.status_code == 404 and "not ready" in r.json()["error"]["message"]
    assert (await client.get(f"{base}/other", params={"token": token})).status_code == 404


class FakeSocket:
    def __init__(self, fail=False):
        self.sent: list[str] = []
        self.fail = fail

    async def send_text(self, text):
        if self.fail:
            raise RuntimeError("closed")
        self.sent.append(text)


async def test_broadcaster_relays_and_records_latency(client):
    doc = await insert_incident(detected_at=datetime.now(UTC) - timedelta(milliseconds=250))
    b = Broadcaster()
    good, dead = FakeSocket(), FakeSocket(fail=True)
    b.clients.update({good, dead})
    sent = await b.handle(event_payload(doc))
    assert sent == 1 and dead not in b.clients and len(good.sent) == 1
    latencies = await get_redis().lrange(ALERT_LATENCY_KEY, 0, -1)
    assert len(latencies) == 1 and 250 <= float(latencies[0]) < 5000
    stored = await get_db().incidents.find_one({"_id": doc["_id"]})
    assert stored["delivery"]["latency_ms"] == pytest.approx(float(latencies[0]))
    # Updates are relayed but do not count as a second delivery.
    await b.handle(event_payload(doc, "incident.updated"))
    assert len(good.sent) == 2 and await get_redis().llen(ALERT_LATENCY_KEY) == 1
    _, h = await auth_headers(client, Role.OFFICER)
    stats = (await client.get("/api/v1/incidents/latency", headers=h)).json()
    assert stats["samples"] == 1 and stats["under_1s_share"] in (0.0, 1.0)


async def test_websocket_rejects_bad_token():
    from app.api.v1.incidents import ws_user
    from app.services.incident_service import latency_stats

    assert await ws_user(get_db(), None) is None
    assert await ws_user(get_db(), "garbage") is None
    assert (await latency_stats())["samples"] == 0


def test_eigencam_on_real_model():
    """Runs only where PyTorch + Ultralytics are installed (the vision image / ml venv), not in the API CI job."""
    pytest.importorskip("torch")
    ultralytics = pytest.importorskip("ultralytics")
    from app.core.config import get_settings
    from app.ml.xai import EigenCAM

    weights = get_settings().model_path
    if not os.path.isfile(weights):
        pytest.skip("PPE weights not present")
    frame = np.random.default_rng(0).integers(0, 255, (240, 320, 3), dtype=np.uint8)
    cam = EigenCAM(ultralytics.YOLO(weights), imgsz=320)(frame)
    assert cam.shape == (240, 320) and cam.min() >= 0.0 and cam.max() == pytest.approx(1.0)
