import io

from app.core.database import get_db
from app.core.redis import get_redis, get_redis_bytes
from app.ml.keys import CONTROL_CHANNEL, frame_key, snapshot_key, status_key
from app.models.user import Role
from tests.conftest import auth_headers

RTSP = {"name": "Gate 1", "location": "North gate", "source_type": "rtsp", "source_uri": "rtsp://cam:secret@10.0.0.5/s1"}


async def create(client, headers, **overrides):
    r = await client.post("/api/v1/cameras", headers=headers, json={**RTSP, **overrides})
    assert r.status_code == 201, r.text
    return r.json()


async def test_admin_creates_camera_and_credentials_are_masked(client, admin):
    _, headers = admin
    cam = await create(client, headers)
    assert cam["source_display"] == "rtsp://***@10.0.0.5/s1"
    assert "source_uri" not in cam
    assert cam["status"]["state"] == "offline"
    assert cam["fps_target"] == 5
    log = await get_db().audit_logs.find_one({"action": "camera.create"})
    assert "secret" not in str(log)


async def test_officer_can_list_but_not_create(client):
    _, headers = await auth_headers(client, Role.OFFICER)
    assert (await client.get("/api/v1/cameras", headers=headers)).status_code == 200
    r = await client.post("/api/v1/cameras", headers=headers, json=RTSP)
    assert r.status_code == 403


async def test_source_validation(client, admin):
    _, headers = admin
    cases = [
        {"source_type": "rtsp", "source_uri": "http://x"},
        {"source_type": "http", "source_uri": "rtsp://x"},
        {"source_type": "device", "source_uri": "abc"},
        {"source_type": "file", "source_uri": "../../etc/passwd"},
    ]
    for case in cases:
        r = await client.post("/api/v1/cameras", headers=headers, json={**RTSP, **case})
        assert r.status_code == 422, case


async def test_status_comes_from_worker_heartbeat(client, admin):
    _, headers = admin
    cam = await create(client, headers)
    await get_redis().hset(
        status_key(cam["id"]), mapping={"state": "online", "fps": "4.8", "model": "ppe-yolo26n", "people": "3"}
    )
    r = await client.get(f"/api/v1/cameras/{cam['id']}", headers=headers)
    status = r.json()["status"]
    assert status == {**status, "state": "online", "fps": 4.8, "people": 3, "model": "ppe-yolo26n"}


async def test_disabled_camera_reports_disabled(client, admin):
    _, headers = admin
    cam = await create(client, headers, enabled=False)
    assert cam["status"]["state"] == "disabled"


async def test_update_revalidates_source_and_notifies_worker(client, admin):
    _, headers = admin
    cam = await create(client, headers)
    pubsub = get_redis().pubsub()
    await pubsub.subscribe(CONTROL_CHANNEL)
    r = await client.patch(f"/api/v1/cameras/{cam['id']}", headers=headers, json={"source_type": "http"})
    assert r.status_code == 422  # rtsp URL is not valid for http
    r = await client.patch(
        f"/api/v1/cameras/{cam['id']}", headers=headers, json={"enabled": False, "fps_target": 10, "name": "Gate A"}
    )
    assert r.status_code == 200
    assert r.json()["enabled"] is False and r.json()["fps_target"] == 10
    messages = []
    for _ in range(5):
        m = await pubsub.get_message(ignore_subscribe_messages=True, timeout=0.1)
        if m:
            messages.append(m["data"])
    assert f"camera_changed:{cam['id']}" in messages


async def test_upload_video_then_create_file_camera_and_delete_removes_file(client, admin):
    from app.services import storage

    _, headers = admin
    r = await client.post(
        "/api/v1/cameras/upload", headers=headers, files={"file": ("site.mp4", io.BytesIO(b"fake-video"), "video/mp4")}
    )
    assert r.status_code == 201, r.text
    key = r.json()["source_uri"]
    assert key.startswith("videos/") and storage.path_for(key).exists()
    cam = await create(client, headers, source_type="file", source_uri=key)
    assert cam["source_display"] == "Uploaded video"
    r = await client.delete(f"/api/v1/cameras/{cam['id']}", headers=headers)
    assert r.status_code == 204
    assert not storage.path_for(key).exists()


async def test_upload_rejects_wrong_type_and_empty(client, admin):
    _, headers = admin
    r = await client.post("/api/v1/cameras/upload", headers=headers, files={"file": ("x.exe", io.BytesIO(b"x"), "app/x")})
    assert r.status_code == 400 and r.json()["error"]["code"] == "unsupported_file"
    r = await client.post("/api/v1/cameras/upload", headers=headers, files={"file": ("x.mp4", io.BytesIO(b""), "video/mp4")})
    assert r.status_code == 400 and r.json()["error"]["code"] == "empty_file"


async def test_delete_camera_removes_zones(client, admin):
    _, headers = admin
    cam = await create(client, headers)
    await client.post(
        f"/api/v1/cameras/{cam['id']}/zones",
        headers=headers,
        json={"name": "Z", "polygon": [[0.1, 0.1], [0.5, 0.1], [0.5, 0.5]]},
    )
    assert await get_db().zones.count_documents({}) == 1
    await client.delete(f"/api/v1/cameras/{cam['id']}", headers=headers)
    assert await get_db().zones.count_documents({}) == 0


async def test_snapshot_requires_token_and_returns_jpeg(client, admin):
    _, headers = admin
    cam = await create(client, headers)
    token = headers["Authorization"].split()[1]
    assert (await client.get(f"/api/v1/cameras/{cam['id']}/snapshot")).status_code == 401
    r = await client.get(f"/api/v1/cameras/{cam['id']}/snapshot?token={token}")
    assert r.status_code == 404  # worker hasn't produced a frame yet
    await get_redis_bytes().set(snapshot_key(cam["id"]), b"\xff\xd8jpeg")
    r = await client.get(f"/api/v1/cameras/{cam['id']}/snapshot?token={token}")
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg" and r.content == b"\xff\xd8jpeg"


async def test_mjpeg_generator_yields_multipart_frames(client, admin):
    """Drive the stream generator directly: httpx's test transport can't end an endless response."""
    from app.api.v1.cameras import _mjpeg

    class FakeRequest:
        def __init__(self):
            self.checks = 0

        async def is_disconnected(self):
            self.checks += 1
            return self.checks > 3

    await get_redis_bytes().set(frame_key("cam1"), b"\xff\xd8frame1")
    parts = [p async for p in _mjpeg(FakeRequest(), "cam1", fps=30)]
    assert len(parts) == 1  # the same frame is not re-sent
    assert parts[0].startswith(b"--frame\r\nContent-Type: image/jpeg") and b"frame1" in parts[0]


async def test_stream_endpoint_rejects_missing_or_bad_token(client, admin):
    _, headers = admin
    cam = await create(client, headers)
    assert (await client.get(f"/api/v1/cameras/{cam['id']}/stream")).status_code == 401
    assert (await client.get(f"/api/v1/cameras/{cam['id']}/stream?token=bad")).status_code == 401


async def test_unknown_camera_404(client, admin):
    _, headers = admin
    r = await client.get("/api/v1/cameras/64b000000000000000000000", headers=headers)
    assert r.status_code == 404
