"""Analytics: every number is checked against a direct computation over the same documents."""

import csv
import io
import os
from collections import Counter
from datetime import UTC, datetime, timedelta
from statistics import mean
from zoneinfo import ZoneInfo

import fakeredis
from bson import ObjectId
from pymongo import MongoClient

from app.core.database import get_db
from app.ml.detector import Detection
from app.ml.incidents import IncidentWriter, compliance_bucket
from app.ml.rules import compliance_counts
from app.models.user import Role
from app.scripts.seed_demo_week import DemoZone, generate
from app.services.analytics_service import Scope, bucket_starts, safe_cell
from tests.conftest import auth_headers

TZ = "Asia/Kolkata"
UNTIL = datetime(2026, 12, 6, 6, 0, tzinfo=UTC)
SINCE = UNTIL - timedelta(days=7)
CAM_A, CAM_B = ObjectId(), ObjectId()
OFFICER = {"_id": ObjectId(), "name": "Owen Officer"}
ZONES = [
    DemoZone(ObjectId(), "Dock apron", "ppe_required", 4, ["helmet", "vest"], 0.84, CAM_A, "Loading bay"),
    DemoZone(ObjectId(), "Forklift lane", "restricted", 5, [], None, CAM_A, "Loading bay"),
    DemoZone(ObjectId(), "Picking aisle", "ppe_required", 2, ["helmet", "vest", "mask"], 0.91, CAM_B, "Aisle"),
]
PARAMS = {"from": SINCE.isoformat(), "to": UNTIL.isoformat(), "tz": TZ}


async def seed() -> tuple[list[dict], list[dict]]:
    db = get_db()
    incidents, buckets = generate(ZONES, SINCE - timedelta(days=7), UNTIL + timedelta(days=1), TZ, OFFICER, seed=3)
    await db.incidents.insert_many(incidents)
    await db.compliance.insert_many(buckets)
    for cam, name in ((CAM_A, "Loading bay"), (CAM_B, "Aisle")):
        await db.cameras.insert_one({"_id": cam, "name": name, "location": None})
    in_range = [i for i in incidents if SINCE <= i["detected_at"] < UNTIL]
    comp = [b for b in buckets if SINCE <= b["bucket"] < UNTIL]
    assert len(in_range) > 50  # the fixture must actually exercise the pipelines
    return in_range, comp


def mean_s(values: list[float]) -> float | None:
    return round(mean(values), 1) if values else None


async def test_kpis_match_direct_computation(client):
    _, h = await auth_headers(client, Role.MANAGER)
    inc, comp = await seed()
    r = await client.get("/api/v1/analytics/kpis", headers=h, params=PARAMS)
    assert r.status_code == 200
    k = r.json()
    assert k["incidents"] == len(inc)
    assert k["by_severity"] == {s: sum(i["severity"] == s for i in inc) for s in ("critical", "high", "medium", "low")}
    people = sum(b["person_frames"] for b in comp)
    assert k["person_frames"] == people
    assert k["compliance"] == round(sum(b["compliant_frames"] for b in comp) / people, 4)
    acked = [(i["acknowledged_at"] - i["detected_at"]).total_seconds() for i in inc if i["acknowledged_at"]]
    assert k["mtta_n"] == len(acked) and abs(k["mtta_s"] - mean_s(acked)) <= 0.1
    closed = [(i["closed_at"] - i["detected_at"]).total_seconds() for i in inc if i["status"] == "resolved" and i["closed_at"]]
    assert k["mttr_n"] == len(closed) and abs(k["mttr_s"] - mean_s(closed)) <= 0.1
    st = Counter(i["status"] for i in inc)
    assert k["false_positive_rate"] == round(st["false_positive"] / (st["resolved"] + st["false_positive"]), 4)
    prev = await get_db().incidents.count_documents({"detected_at": {"$gte": SINCE - timedelta(days=7), "$lt": SINCE}})
    assert k["incidents_previous"] == prev and k["demo_incidents"] == len(inc)
    # Camera filter narrows everything.
    r = await client.get("/api/v1/analytics/kpis", headers=h, params={**PARAMS, "camera_id": str(CAM_B)})
    assert r.json()["incidents"] == sum(i["camera_id"] == CAM_B for i in inc)


async def test_trends_bucket_by_local_day(client):
    _, h = await auth_headers(client, Role.MANAGER)
    inc, comp = await seed()
    body = (await client.get("/api/v1/analytics/trends", headers=h, params=PARAMS)).json()
    assert body["unit"] == "day"
    z = ZoneInfo(TZ)
    per_day = Counter(i["detected_at"].astimezone(z).date() for i in inc)
    got = {datetime.fromisoformat(p["start"]).astimezone(z).date(): p for p in body["points"]}
    assert len(got) == 8  # a 7-day range that starts and ends mid-day touches 8 local days
    for day, p in got.items():
        assert p["total"] == per_day.get(day, 0)
        assert p["total"] == p["critical"] + p["high"] + p["medium"] + p["low"]
        day_comp = [b for b in comp if b["bucket"].astimezone(z).date() == day]
        people = sum(b["person_frames"] for b in day_comp)
        assert p["person_frames"] == people
    assert sum(p["total"] for p in body["points"]) == len(inc)


async def test_trends_use_hours_for_short_ranges(client):
    _, h = await auth_headers(client, Role.MANAGER)
    inc, _ = await seed()
    params = {**PARAMS, "from": (UNTIL - timedelta(days=1)).isoformat()}
    body = (await client.get("/api/v1/analytics/trends", headers=h, params=params)).json()
    assert body["unit"] == "hour" and len(body["points"]) == 25  # 11:30 to 11:30 IST touches 25 local hours
    # IST is UTC+5:30, so local hour starts fall on :30 UTC.
    assert all(datetime.fromisoformat(p["start"]).minute == 30 for p in body["points"])
    assert sum(p["total"] for p in body["points"]) == sum(i["detected_at"] >= UNTIL - timedelta(days=1) for i in inc)


async def test_heatmap_zone_by_local_hour(client):
    _, h = await auth_headers(client, Role.MANAGER)
    inc, _ = await seed()
    body = (await client.get("/api/v1/analytics/heatmap", headers=h, params=PARAMS)).json()
    z = ZoneInfo(TZ)
    for row in body["rows"]:
        mine = [i for i in inc if str(i["zone_id"]) == row["zone_id"]]
        assert row["hours"] == [sum(i["detected_at"].astimezone(z).hour == hr for i in mine) for hr in range(24)]
        assert row["total"] == len(mine)
    assert [r["total"] for r in body["rows"]] == sorted((r["total"] for r in body["rows"]), reverse=True)
    assert sum(body["rows"][0]["hours"][0:6]) == 0  # no work before 06:00 local in the demo pattern
    assert body["max"] == max(max(r["hours"]) for r in body["rows"])


async def test_cameras_and_violation_types(client):
    _, h = await auth_headers(client, Role.MANAGER)
    inc, comp = await seed()
    cams = (await client.get("/api/v1/analytics/cameras", headers=h, params=PARAMS)).json()["cameras"]
    assert [c["camera_name"] for c in cams] == sorted(
        ["Loading bay", "Aisle"], key=lambda n: -sum(i["camera_name"] == n for i in inc)
    )
    for c in cams:
        mine = [i for i in inc if str(i["camera_id"]) == c["camera_id"]]
        assert c["incidents"] == len(mine)
        assert c["severe"] == sum(i["severity"] in ("critical", "high") for i in mine)
        assert c["open"] == sum(i["status"] in ("open", "acknowledged") for i in mine)
        cb = [b for b in comp if str(b["camera_id"]) == c["camera_id"]]
        assert c["compliance"] == round(sum(b["compliant_frames"] for b in cb) / sum(b["person_frames"] for b in cb), 4)
    vt = (await client.get("/api/v1/analytics/violation-types", headers=h, params=PARAMS)).json()["violations"]
    assert {v["violation"]: v["incidents"] for v in vt} == Counter(i["violation"] for i in inc)
    helmet = next(v for v in vt if v["violation"] == "no_helmet")
    mine = [i for i in inc if i["violation"] == "no_helmet"]
    assert helmet["avg_risk"] == round(mean(i["risk_score"] for i in mine), 1)


async def test_empty_range_is_calm(client):
    _, h = await auth_headers(client, Role.MANAGER)
    k = (await client.get("/api/v1/analytics/kpis", headers=h)).json()
    assert k["incidents"] == 0 and k["compliance"] is None and k["mtta_s"] is None and k["false_positive_rate"] is None
    t = (await client.get("/api/v1/analytics/trends", headers=h)).json()
    assert t["unit"] == "day" and all(p["total"] == 0 for p in t["points"])
    hm = (await client.get("/api/v1/analytics/heatmap", headers=h)).json()
    assert hm["rows"] == [] and hm["max"] == 0


async def test_validation_and_auth(client):
    _, h = await auth_headers(client, Role.MANAGER)
    assert (await client.get("/api/v1/analytics/kpis")).status_code == 401
    _, oh = await auth_headers(client, Role.OFFICER)
    assert (await client.get("/api/v1/analytics/kpis", headers=oh)).status_code == 403
    assert (await client.get("/api/v1/analytics/export.csv", headers=oh)).status_code == 403
    bad = [
        {"tz": "Mars/Olympus"},
        {"from": UNTIL.isoformat(), "to": SINCE.isoformat()},
        {"from": (UNTIL - timedelta(days=400)).isoformat(), "to": UNTIL.isoformat()},
        {"camera_id": "nope"},
    ]
    for params in bad:
        r = await client.get("/api/v1/analytics/kpis", headers=h, params=params)
        assert r.status_code in (404, 422), params


async def test_legacy_zone_names_work_without_system_tzdata(client):
    """Windows/Chrome report India as "Asia/Calcutta". python:3.11-slim's system zone files lack
    that old name, so the API must fall back to the bundled tzdata package. Simulate the slim image
    by hiding the system zone files."""
    import zoneinfo

    _, h = await auth_headers(client, Role.MANAGER)
    saved = zoneinfo.TZPATH
    zoneinfo.reset_tzpath(to=[])
    try:
        zoneinfo.ZoneInfo.clear_cache()
        for tz in ("Asia/Calcutta", "Asia/Kolkata", "US/Eastern"):
            r = await client.get("/api/v1/analytics/kpis", headers=h, params={**PARAMS, "tz": tz})
            assert r.status_code == 200, (tz, r.text)
    finally:
        zoneinfo.reset_tzpath(to=list(saved))
        zoneinfo.ZoneInfo.clear_cache()


async def test_csv_export(client):
    user, h = await auth_headers(client, Role.MANAGER)
    inc, _ = await seed()
    await get_db().incidents.update_one({"_id": inc[0]["_id"]}, {"$set": {"zone_name": '=HYPERLINK("http://x")'}})
    r = await client.get("/api/v1/analytics/export.csv", headers=h, params=PARAMS)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(r.text)))
    assert len(rows) == len(inc)
    first = rows[0]
    assert first["id"] == str(inc[0]["_id"]) and first["zone"].startswith("'=") and first["demo"] == "yes"
    assert first["detected_at_local"].endswith("+05:30")
    audit = await get_db().audit_logs.find_one({"action": "analytics.export"})
    assert audit and audit["actor_id"] == user["_id"]


def test_safe_cell():
    assert safe_cell("=1+1") == "'=1+1" and safe_cell("-5") == "'-5" and safe_cell("ok") == "ok" and safe_cell(-5) == -5


def test_bucket_starts_dst_and_offsets():
    # London switches to winter time on 2026-10-25: that day is 25 hours long, starts still at local midnight.
    sc = Scope(datetime(2026, 10, 24, 12, tzinfo=UTC), datetime(2026, 10, 27, tzinfo=UTC), "Europe/London")
    starts = bucket_starts(sc, "day")
    assert [s.astimezone(ZoneInfo("Europe/London")).hour for s in starts] == [0, 0, 0]
    assert starts[2] - starts[1] == timedelta(hours=25)


def test_compliance_counts_and_writer_flush():
    zone = {"_id": ObjectId(), "zone_type": "ppe_required", "required_ppe": ["helmet", "vest"], "active": True}
    zid = str(zone["_id"])
    a = Detection("Person", 0.9, (0.1, 0.2, 0.3, 0.9), track_id=1, zone_ids=[zid])
    b = Detection("Person", 0.9, (0.5, 0.2, 0.7, 0.9), track_id=2, zone_ids=[zid])
    outside = Detection("Person", 0.9, (0.8, 0.2, 0.9, 0.9), track_id=3, zone_ids=[])
    no_helmet_a = Detection("no_helmet", 0.8, (0.15, 0.2, 0.25, 0.3))
    weak_no_vest_b = Detection("no_vest", 0.3, (0.55, 0.4, 0.65, 0.6))
    counts = compliance_counts([a, b, outside, no_helmet_a, weak_no_vest_b], [zone], min_confidence=0.45)
    assert counts == {zid: [2, 1]}  # a is missing a helmet; b's weak no_vest box doesn't count

    db = MongoClient(os.environ.get("MONGO_URI", "mongodb://localhost:27017"), tz_aware=True)[os.environ["MONGO_DB"]]
    writer = IncidentWriter(fakeredis.FakeRedis(), db, heatmaps=False)
    cam = str(ObjectId())
    t = datetime(2026, 12, 6, 10, 7, 30, tzinfo=UTC)
    writer.compliance(cam, t, counts)
    writer.compliance(cam, t + timedelta(minutes=5), counts)  # same 15-minute bucket
    writer.compliance(cam, t + timedelta(minutes=10), counts)  # next bucket
    assert writer.flush_compliance() == 2 and writer.flush_compliance() == 0
    writer.compliance(cam, t, counts)
    writer.flush_compliance()
    rows = list(db.compliance.find({"camera_id": ObjectId(cam)}).sort("bucket", 1))
    assert [r["bucket"] for r in rows] == [compliance_bucket(t), compliance_bucket(t + timedelta(minutes=10))]
    assert (rows[0]["person_frames"], rows[0]["compliant_frames"]) == (6, 3)
    db.client.close()


async def test_actions_record_ack_and_close_times(client):
    _, h = await auth_headers(client, Role.OFFICER)
    inc, _ = await seed()
    doc = next(i for i in inc if i["status"] == "open") if any(i["status"] == "open" for i in inc) else None
    if doc is None:
        doc = inc[0]
        await get_db().incidents.update_one(
            {"_id": doc["_id"]}, {"$set": {"status": "open", "acknowledged_at": None, "closed_at": None}}
        )
    url = f"/api/v1/incidents/{doc['_id']}/actions"
    r = await client.post(url, headers=h, json={"action": "resolve"})
    body = r.json()
    assert body["acknowledged_at"] and body["closed_at"]  # closing without acknowledging counts as acknowledging
