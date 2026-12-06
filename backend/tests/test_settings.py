"""Runtime settings (validation, audit, worker reload), the model list and the audit log API."""

from datetime import UTC, datetime, timedelta

import pytest

from app.core.config import get_settings
from app.core.database import get_db
from app.ml.risk import WEIGHTS, compute_risk
from app.models.user import Role
from app.services import settings_service
from tests.conftest import auth_headers
from tests.test_worker import cam_doc, make_worker


async def test_defaults_come_from_env(client):
    _, h = await auth_headers(client, Role.OFFICER)
    r = await client.get("/api/v1/settings", headers=h)
    assert r.status_code == 200
    s = get_settings()
    body = r.json()
    assert body["detect_confidence"] == s.detect_confidence and body["rule_min_hits"] == s.rule_min_hits
    assert body["active_model"] == "ppe-yolov8n.pt" and body["risk_weights"] == WEIGHTS
    assert body["version"] == 0 and body["defaults"]["alert_cooldown_seconds"] == s.alert_cooldown_seconds


async def test_admin_changes_are_validated_audited_and_announced(client):
    from app.core.redis import get_redis

    _, officer = await auth_headers(client, Role.OFFICER)
    _, manager = await auth_headers(client, Role.MANAGER)
    _, h = await auth_headers(client, Role.ADMIN)
    assert (await client.patch("/api/v1/settings", headers=officer, json={"rule_min_hits": 4})).status_code == 403
    assert (await client.patch("/api/v1/settings", headers=manager, json={"rule_min_hits": 4})).status_code == 403

    pubsub = get_redis().pubsub()
    await pubsub.subscribe("vision:control")
    r = await client.patch(
        "/api/v1/settings",
        headers=h,
        json={"rule_min_hits": 4, "alert_cooldown_seconds": 30, "active_model": "ppe-yolo26n.pt"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["rule_min_hits"] == 4 and body["alert_cooldown_seconds"] == 30 and body["version"] == 1
    assert body["active_model"] == "ppe-yolo26n.pt" and body["updated_by_name"] == "Test admin"
    msgs = [await pubsub.get_message(ignore_subscribe_messages=True, timeout=1) for _ in range(2)]
    assert any(m and m["data"] == "settings:runtime" for m in msgs)

    log = await get_db().audit_logs.find_one({"action": "settings.update"})
    assert log["changes"]["rule_min_hits"] == {"from": get_settings().rule_min_hits, "to": 4}
    assert set(log["changes"]) == {"rule_min_hits", "alert_cooldown_seconds", "active_model"}

    # No change: no new version, no audit entry.
    r = await client.patch("/api/v1/settings", headers=h, json={"rule_min_hits": 4})
    assert r.json()["version"] == 1 and await get_db().audit_logs.count_documents({"action": "settings.update"}) == 1


@pytest.mark.parametrize(
    ("patch", "field"),
    [
        ({"rule_min_hits": 20, "rule_window_frames": 10}, "rule_min_hits"),
        ({"detect_confidence": 0.99}, "detect_confidence"),
        ({"active_model": "../../etc/passwd"}, "active_model"),
        ({"active_model": "missing.pt"}, "active_model"),
        ({"risk_weights": {"hazard": 0.9}}, "risk_weights"),
        ({"unknown": 1}, "unknown"),
    ],
)
async def test_invalid_settings_are_rejected(client, patch, field):
    _, h = await auth_headers(client, Role.ADMIN)
    r = await client.patch("/api/v1/settings", headers=h, json=patch)
    assert r.status_code == 422, r.text
    assert r.json()["error"]["details"][0]["field"].startswith(field)
    assert await get_db().settings.count_documents({}) == 0


async def test_risk_weights_can_be_rebalanced(client):
    _, h = await auth_headers(client, Role.ADMIN)
    new = {"hazard": 0.5, "zone": 0.2, "repeat": 0.1, "confidence": 0.1, "persistence": 0.1}
    r = await client.patch("/api/v1/settings", headers=h, json={"risk_weights": new})
    assert r.status_code == 200 and r.json()["risk_weights"] == new
    a = compute_risk("no_helmet", 3, 0.8, 2.0, 1)
    b = compute_risk("no_helmet", 3, 0.8, 2.0, 1, new)
    assert b["score"] > a["score"] and b["factors"][0]["weight"] == 0.5


async def test_model_list_shows_metrics_and_the_active_model(client):
    _, h = await auth_headers(client, Role.ADMIN)
    _, officer = await auth_headers(client, Role.OFFICER)
    assert (await client.get("/api/v1/models", headers=officer)).status_code == 403
    models = {m["file"]: m for m in (await client.get("/api/v1/models", headers=h)).json()}
    assert set(models) >= {"ppe-yolov8n.pt", "ppe-yolo26n.pt"}
    assert models["ppe-yolov8n.pt"]["active"] and models["ppe-yolov8n.pt"]["metrics"]["map50_95"] == 0.5442
    assert models["ppe-yolo26n.pt"]["metrics"]["epochs"] == 7 and not models["ppe-yolo26n.pt"]["active"]


def test_model_list_without_registry(tmp_path):
    (tmp_path / "custom.pt").write_bytes(b"x" * 2048)
    s = get_settings().model_copy(update={"model_path": str(tmp_path / "custom.pt")})
    [m] = settings_service.list_models(s)
    assert m["file"] == "custom.pt" and m["label"] == "custom" and m["metrics"]["map50"] is None
    (tmp_path / "models.json").write_text("not json")
    assert settings_service.list_models(s)[0]["label"] == "custom"


async def test_worker_restarts_cameras_with_new_settings(app, monkeypatch):
    w, db = make_worker(monkeypatch)
    cam = cam_doc(name="A")
    db.cameras.insert_one(cam)
    w.reconcile()
    first = w.runners[str(cam["_id"])]
    assert first.rules.s.min_hits == get_settings().rule_min_hits
    assert w.model_path().endswith("ppe-yolov8n.pt")

    w.reconcile()  # nothing changed: same runner
    assert w.runners[str(cam["_id"])] is first

    db.settings.update_one(
        {"_id": "runtime"},
        {
            "$set": {"rule_min_hits": 3, "rule_window_frames": 5, "active_model": "ppe-yolo26n.pt", "enable_heatmaps": False},
            "$inc": {"version": 1},
        },
        upsert=True,
    )
    w.reconcile()
    second = w.runners[str(cam["_id"])]
    assert first.stopped and second is not first
    assert second.rules.s.min_hits == 3 and second.rules.s.window == 5
    assert w.model_path().endswith("ppe-yolo26n.pt") and w.incidents.heatmaps is False
    assert w.incidents.explainer.model_path.endswith("ppe-yolo26n.pt")
    db.client.close()


# ---- audit log ------------------------------------------------------------------------------------


async def test_audit_log_lists_filters_and_is_admin_only(client):
    admin, h = await auth_headers(client, Role.ADMIN)
    _, manager = await auth_headers(client, Role.MANAGER)
    db = get_db()
    now = datetime.now(UTC)
    await db.audit_logs.insert_many(
        [
            {"action": "incident.resolve", "entity_type": "incident", "entity_id": "i1", "actor_email": "o@x.com", "ts": now},
            {
                "action": "incident.acknowledge",
                "entity_type": "incident",
                "entity_id": "i2",
                "actor_email": "o@x.com",
                "ts": now - timedelta(days=2),
            },
            {
                "action": "camera.create",
                "entity_type": "camera",
                "entity_id": "c1",
                "actor_email": "a@x.com",
                "ts": now - timedelta(hours=1),
            },
        ]
    )
    assert (await client.get("/api/v1/audit-logs", headers=manager)).status_code == 403
    r = (await client.get("/api/v1/audit-logs", headers=h)).json()
    # The admin's own login is audited too.
    assert r["total"] >= 3 and r["items"][0]["ts"] >= r["items"][1]["ts"]
    r = (await client.get("/api/v1/audit-logs", headers=h, params={"action": "incident"})).json()
    assert {i["entity_id"] for i in r["items"]} == {"i1", "i2"}
    r = (await client.get("/api/v1/audit-logs", headers=h, params={"action": "incident.resolve"})).json()
    assert r["total"] == 1
    r = (await client.get("/api/v1/audit-logs", headers=h, params={"q": "A@X", "entity_type": "camera"})).json()
    assert [i["entity_id"] for i in r["items"]] == ["c1"]
    since = (now - timedelta(days=1)).isoformat()
    r = (await client.get("/api/v1/audit-logs", headers=h, params={"since": since, "action": "incident", "page_size": 1})).json()
    assert r["total"] == 1 and len(r["items"]) == 1
    r = await client.get("/api/v1/audit-logs", headers=h, params={"action": "x; drop"})
    assert r.status_code == 422
    actions = (await client.get("/api/v1/audit-logs/actions", headers=h)).json()
    assert {"incident.resolve", "camera.create"} <= set(actions)
    assert admin
