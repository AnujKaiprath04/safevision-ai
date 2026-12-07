"""Offline video analysis: the processing loop (fake detector, real video file) and the API."""

import io
from pathlib import Path

import cv2
import numpy as np
import pytest
from bson import ObjectId
from pymongo import MongoClient

from app.core.config import get_settings
from app.core.database import get_db
from app.ml import video
from app.ml.detector import Detection, ModelInfo
from app.ml.rules import RuleSettings
from app.models.user import Role
from tests.conftest import auth_headers

FPS, FRAMES = 10, 60  # a 6-second clip


def make_clip(path: Path, frames: int = FRAMES) -> bytes:
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (160, 120))
    for i in range(frames):
        img = np.full((120, 160, 3), (i * 4) % 255, np.uint8)
        w.write(img)
    w.release()
    return path.read_bytes()


class ScriptedDetector:
    """Person without a helmet from processed frame `start` to `stop`; then the same person lying down."""

    info = ModelInfo(name="fake-ppe", is_ppe=True, classes=["person", "no_helmet"])

    def __init__(self, start: int = 5, stop: int = 20) -> None:
        self.n = 0
        self.start, self.stop = start, stop

    def __call__(self, frame: np.ndarray) -> list[Detection]:
        self.n += 1
        if self.start <= self.n < self.stop:
            return [
                Detection("person", 0.9, (0.3, 0.2, 0.5, 0.9), track_id=1),
                Detection("no_helmet", 0.8, (0.35, 0.2, 0.45, 0.3), track_id=2),
            ]
        return [Detection("person", 0.9, (0.3, 0.2, 0.5, 0.9), track_id=1)]


@pytest.fixture
def sync_db():
    s = get_settings()
    client = MongoClient(s.mongo_uri, tz_aware=True)
    yield client[s.mongo_db]
    client.close()


@pytest.fixture(autouse=True)
def fake_detector():
    video.set_detector_factory(ScriptedDetector)
    yield
    video.set_detector_factory(None)


def test_analyze_finds_the_violation_at_the_right_time(sync_db, tmp_path):
    clip = tmp_path / "clip.mp4"
    make_clip(clip)
    oid = sync_db.video_jobs.insert_one({"status": "running"}).inserted_id
    ticks = iter(range(10_000))
    summary = video.analyze(
        sync_db,
        str(oid),
        str(clip),
        ScriptedDetector(),
        sample_fps=5,
        required_ppe=["helmet", "vest"],
        rule_settings=RuleSettings(window=5, min_hits=3, cooldown_s=60, min_confidence=0.45),
        clock=lambda: float(next(ticks)),  # every frame looks one second apart: progress written each frame
    )
    assert summary["frames_done"] == 30 and summary["findings_count"] == 1 and summary["model"] == "fake-ppe"
    [f] = list(sync_db.video_findings.find({"job_id": oid}))
    # Processed frame 5 is video frame 8 (every 2nd frame at 10 fps) = 0.8 s; 3 sightings -> confirmed at 1.2 s.
    assert f["violation"] == "no_helmet" and f["t_start"] == 0.8 and f["t_alert"] == 1.2
    assert f["t_end"] >= 3.0 and f["sightings"] > 1
    assert any("Whole frame" in line for line in f["rule_trace"]) and "00:01" in f["rule_trace"][-1]
    assert Path(get_settings().storage_dir, f["snapshot_key"]).is_file()
    pts = summary["timeline"]["points"]
    assert summary["timeline"]["step_s"] == 1 and len(pts) == 6
    assert pts[0]["people"] == 1 and pts[1]["violations"]["no_helmet"] > 0 and pts[5]["violations"] == {}
    job = sync_db.video_jobs.find_one({"_id": oid})
    assert job["duration_s"] == 6.0 and job["skip"] == 2 and job["progress"] >= 90


def test_cancel_stops_the_loop(sync_db, tmp_path):
    clip = tmp_path / "clip.mp4"
    make_clip(clip)
    oid = sync_db.video_jobs.insert_one({"status": "running", "cancel_requested": True}).inserted_id
    ticks = iter(range(10_000))
    with pytest.raises(video.Cancelled):
        video.analyze(
            sync_db,
            str(oid),
            str(clip),
            ScriptedDetector(),
            sample_fps=5,
            required_ppe=["helmet"],
            rule_settings=RuleSettings(),
            clock=lambda: float(next(ticks)),
        )


def test_bad_file_and_long_timelines():
    with pytest.raises(ValueError, match="could not be opened"):
        video.analyze(
            None,
            str(ObjectId()),
            "/nope.mp4",
            ScriptedDetector(),
            sample_fps=5,
            required_ppe=["helmet"],
            rule_settings=RuleSettings(),
        )
    tl = video.bucket_timeline({0: {"people": 2, "no_vest": 1}, 1500: {"people": 1}}, 3600)
    assert tl["step_s"] == 6 and len(tl["points"]) == 600
    assert tl["points"][0] == {"t": 0, "people": 2, "violations": {"no_vest": 1}} and tl["points"][250]["people"] == 1
    assert video.fmt_ts(42) == "00:42" and video.fmt_ts(3725) == "1:02:05"


# ---- API --------------------------------------------------------------------------------------------


async def upload(client, h, tmp_path, **data):
    content = make_clip(tmp_path / "site walk.mp4")
    files = {"file": ("site walk.mp4", io.BytesIO(content), "video/mp4")}
    return await client.post("/api/v1/video-jobs", headers=h, files=files, data={"sample_fps": "5", **data})


async def test_upload_runs_and_reports_findings(client, tmp_path):
    _, h = await auth_headers(client, Role.OFFICER)
    r = await upload(client, h, tmp_path, required_ppe="helmet,vest,helmet")
    assert r.status_code == 202, r.text
    job = r.json()
    assert job["title"] == "site walk" and job["required_ppe"] == ["helmet", "vest"]
    jid = job["id"]
    job = (await client.get(f"/api/v1/video-jobs/{jid}", headers=h)).json()  # the job ran inline (tests)
    assert job["status"] == "done", job.get("error")
    assert job["progress"] == 100 and job["findings_count"] == 1 and job["by_violation"] == {"no_helmet": 1}
    assert job["duration_s"] == 6.0 and job["model"] == "fake-ppe"

    findings = (await client.get(f"/api/v1/video-jobs/{jid}/findings", headers=h)).json()
    assert [f["violation"] for f in findings] == ["no_helmet"] and findings[0]["risk"]["factors"]
    tl = (await client.get(f"/api/v1/video-jobs/{jid}/timeline", headers=h)).json()
    assert len(tl["points"]) == 6
    assert [j["id"] for j in (await client.get("/api/v1/video-jobs", headers=h)).json()] == [jid]

    token = h["Authorization"].split()[1]
    v = await client.get(f"/api/v1/video-jobs/{jid}/video", params={"token": token}, headers={"Range": "bytes=0-99"})
    assert v.status_code == 206 and v.headers["content-type"] == "video/mp4" and len(v.content) == 100
    snap = await client.get(f"/api/v1/video-findings/{findings[0]['id']}/snapshot", params={"token": token})
    assert snap.status_code == 200 and snap.content[:2] == b"\xff\xd8"
    assert (await client.get(f"/api/v1/video-jobs/{jid}/video")).status_code == 401
    assert await get_db().audit_logs.count_documents({"action": "video_job.create"}) == 1


async def test_upload_validation(client, tmp_path):
    _, h = await auth_headers(client, Role.OFFICER)
    r = await upload(client, h, tmp_path, required_ppe="helmet,jetpack")
    assert r.status_code == 422 and r.json()["error"]["details"][0]["field"] == "required_ppe"
    r = await upload(client, h, tmp_path, sample_fps="50")
    assert r.status_code == 422
    fake = {"file": ("clip.mp4", io.BytesIO(b"<html>not a video</html>"), "video/mp4")}
    r = await client.post("/api/v1/video-jobs", headers=h, files=fake)
    assert r.status_code == 400 and r.json()["error"]["code"] == "unsupported_file"
    r = await client.post("/api/v1/video-jobs", headers=h, files={"file": ("x.exe", io.BytesIO(b"MZ"), "application/x")})
    assert r.status_code == 400
    assert await get_db().video_jobs.count_documents({}) == 0


async def test_failed_job_cancel_and_delete(client, tmp_path):
    officer, h = await auth_headers(client, Role.OFFICER)
    _, other = await auth_headers(client, Role.OFFICER)
    _, manager = await auth_headers(client, Role.MANAGER)

    def broken():
        raise RuntimeError("model file is corrupt")

    video.set_detector_factory(broken)
    jid = (await upload(client, h, tmp_path)).json()["id"]
    job = (await client.get(f"/api/v1/video-jobs/{jid}", headers=h)).json()
    assert job["status"] == "failed" and "corrupt" in job["error"]
    assert (await client.get(f"/api/v1/video-jobs/{jid}/timeline", headers=h)).status_code == 409
    assert (await client.post(f"/api/v1/video-jobs/{jid}/cancel", headers=h)).status_code == 409

    # A queued job can be cancelled; the worker then skips it.
    db = get_db()
    await db.video_jobs.update_one({"_id": ObjectId(jid)}, {"$set": {"status": "queued"}})
    r = await client.post(f"/api/v1/video-jobs/{jid}/cancel", headers=h)
    assert r.status_code == 200 and r.json()["cancel_requested"] is True
    s = get_settings()
    sync = MongoClient(s.mongo_uri, tz_aware=True)[s.mongo_db]
    assert video.run_job(sync, jid) == "cancelled" and video.run_job(sync, str(ObjectId())) == "missing"
    sync.client.close()

    assert (await client.delete(f"/api/v1/video-jobs/{jid}", headers=other)).status_code == 403
    assert (await client.delete(f"/api/v1/video-jobs/{jid}", headers=manager)).status_code == 204
    assert (await client.get(f"/api/v1/video-jobs/{jid}", headers=h)).status_code == 404
    assert officer
