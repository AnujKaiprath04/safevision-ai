"""Learning from false positives: hard-negative labels, export zip, admin API."""

import io
import json
import zipfile

from app.core.database import get_db
from app.ml.feedback import DEFAULT_NAMES, write_set, yolo_labels
from app.models.user import Role
from app.services.settings_service import class_names
from app.services.storage import path_for
from tests.conftest import auth_headers
from tests.test_incidents import insert_incident

DETS = [
    {"class_name": "Person", "confidence": 0.9, "bbox": [0.1, 0.1, 0.5, 0.9]},
    {"class_name": "no_helmet", "confidence": 0.7, "bbox": [0.2, 0.1, 0.3, 0.2]},  # the false positive
    {"class_name": "no_helmet", "confidence": 0.5, "bbox": [0.21, 0.11, 0.31, 0.21]},  # same object again
    {"class_name": "vest", "confidence": 0.3, "bbox": [0.2, 0.3, 0.4, 0.6]},  # too unsure to be a label
    {"class_name": "helmet", "confidence": 0.8, "bbox": [0.6, 0.1, 0.7, 0.2]},
    {"class_name": "dog", "confidence": 0.9, "bbox": [0.6, 0.5, 0.7, 0.6]},  # not a class of this model
]


def test_yolo_labels_drop_the_false_positive_and_unsure_boxes():
    lines, removed = yolo_labels(DETS, "no_helmet", [0.2, 0.1, 0.3, 0.2], DEFAULT_NAMES)
    assert removed == 2
    assert lines == ["5 0.300000 0.500000 0.400000 0.800000", "0 0.650000 0.150000 0.100000 0.100000"]
    # A lower pseudo-label threshold keeps the vest.
    assert len(yolo_labels(DETS, "no_helmet", [0.2, 0.1, 0.3, 0.2], DEFAULT_NAMES, min_conf=0.25)[0]) == 3


def test_class_names_come_from_models_json():
    assert class_names("ppe-yolov8n") == DEFAULT_NAMES
    assert class_names("unknown-model") is None and class_names(None) is None


def test_write_set_skips_rows_it_cannot_use():
    rows = [
        {
            "incident_id": "a",
            "violation": "no_helmet",
            "bbox": [0.2, 0.1, 0.3, 0.2],
            "frame_key": "f/a.jpg",
            "frame_detections": DETS,
            "model_version": "m",
        },
        {"incident_id": "b", "violation": "no_vest", "bbox": [0, 0, 1, 1], "frame_key": None, "model_version": "m"},
        {"incident_id": "c", "violation": "no_vest", "bbox": [0, 0, 1, 1], "frame_key": "f/c.jpg", "model_version": "other"},
    ]
    data, summary = write_set(rows, lambda k: b"jpg", lambda m: DEFAULT_NAMES if m == "m" else None)
    assert summary["examples"] == 1 and summary["skipped_no_frame"] == 1 and summary["skipped_unknown_model"] == 1
    z = zipfile.ZipFile(io.BytesIO(data))
    assert set(z.namelist()) == {
        "images/train/fp_a.jpg",
        "labels/train/fp_a.txt",
        "feedback.yaml",
        "manifest.jsonl",
        "summary.json",
    }
    assert z.read("labels/train/fp_a.txt").decode().count("\n") == 2
    assert "11: no_vest" in z.read("feedback.yaml").decode()
    assert json.loads(z.read("manifest.jsonl").decode().splitlines()[0])["removed"] == 2


async def test_false_positive_feedback_export(client):
    _, officer = await auth_headers(client, Role.OFFICER)
    _, admin = await auth_headers(client, Role.ADMIN)
    doc = await insert_incident(model_version="ppe-yolov8n", frame_detections=DETS, bbox=[0.2, 0.1, 0.3, 0.2])
    key = f"incidents/{doc['_id']}/frame.jpg"
    path_for(key).parent.mkdir(parents=True, exist_ok=True)
    path_for(key).write_bytes(b"\xff\xd8fake-jpeg")
    await get_db().incidents.update_one({"_id": doc["_id"]}, {"$set": {"frame_key": key}})
    await insert_incident()  # an incident nobody marked: not exported

    r = await client.post(
        f"/api/v1/incidents/{doc['_id']}/actions",
        headers=officer,
        json={"action": "false_positive", "note": "Cap, not bare head"},
    )
    assert r.status_code == 200, r.text
    fb = await get_db().feedback.find_one({"incident_id": doc["_id"]})
    assert fb["frame_key"] == key and len(fb["frame_detections"]) == len(DETS)

    stats = (await client.get("/api/v1/feedback", headers=admin)).json()
    assert stats["total"] == 1 and stats["with_frame"] == 1 and stats["by_violation"] == {"no_helmet": 1}
    assert (await client.get("/api/v1/feedback", headers=officer)).status_code == 403

    token = admin["Authorization"].split()[1]
    r = await client.get("/api/v1/feedback/export", params={"token": token})
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert z.read(f"images/train/fp_{doc['_id']}.jpg") == b"\xff\xd8fake-jpeg"
    assert json.loads(z.read("manifest.jsonl").decode())["note"] == "Cap, not bare head"
    assert await get_db().audit_logs.count_documents({"action": "feedback.export"}) == 1
    officer_token = officer["Authorization"].split()[1]
    assert (await client.get("/api/v1/feedback/export", params={"token": officer_token})).status_code == 403
