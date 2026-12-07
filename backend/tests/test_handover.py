"""Shift handover: shift arithmetic, facts as of shift end, template validation, schedule, API."""

import json
from datetime import UTC, datetime, time, timedelta

import pytest
from bson import ObjectId

from app.core.config import get_settings
from app.core.database import get_db
from app.models.user import Role
from app.rag.llm import set_llm
from app.reports.handover import (
    PROMPT,
    build_handover_facts,
    ensure_scheduled,
    narrative_facts,
    parse_shift_starts,
    previous_shift,
    shift_containing,
    shift_label,
    template_handover,
)
from app.reports.narrative import allowed_numbers, find_mismatches, narrative_text, write_narrative
from app.scripts.seed_demo_week import DemoZone, generate
from tests import rag_fakes
from tests.conftest import auth_headers

TZ = "Asia/Kolkata"
STARTS = parse_shift_starts("06:00, 14:00,22:00")
CAM = ObjectId()
OFFICER = {"_id": ObjectId(), "name": "Owen Officer"}
ZONES = [
    DemoZone(ObjectId(), "Dock apron", "ppe_required", 4, ["helmet", "vest"], 0.84, CAM, "Loading bay"),
    DemoZone(ObjectId(), "Forklift lane", "restricted", 5, [], None, CAM, "Loading bay"),
]


@pytest.fixture(autouse=True)
def no_llm():
    set_llm(None)
    yield
    from app.rag.llm import reset_llm

    reset_llm()


def ist(y, m, d, hh, mm=0):
    return datetime(y, m, d, hh, mm, tzinfo=UTC) - timedelta(hours=5, minutes=30)


def test_parse_shift_starts():
    assert parse_shift_starts("06:00, 14:00,22:00") == [time(6), time(14), time(22)]
    assert parse_shift_starts("22:00,06:00,06:00") == [time(6), time(22)]
    for bad in ("", "6", "25:00", "06:00,x"):
        with pytest.raises(ValueError):
            parse_shift_starts(bad)


def test_shift_containing_and_previous():
    # 03:00 local is in the night shift that started at 22:00 the day before.
    assert shift_containing(ist(2026, 12, 7, 3), STARTS, TZ) == (ist(2026, 12, 6, 22), ist(2026, 12, 7, 6))
    assert shift_containing(ist(2026, 12, 7, 14), STARTS, TZ) == (ist(2026, 12, 7, 14), ist(2026, 12, 7, 22))
    assert previous_shift(ist(2026, 12, 7, 6, 3), STARTS, TZ) == (ist(2026, 12, 6, 22), ist(2026, 12, 7, 6))
    assert previous_shift(ist(2026, 12, 7, 15), [time(8)], TZ) == (ist(2026, 12, 6, 8), ist(2026, 12, 7, 8))
    assert shift_label(ist(2026, 12, 7, 6), ist(2026, 12, 7, 14), TZ) == "Shift Mon 07 Dec 2026, 06:00 to 14:00"


def incident(at, severity="high", closed=None, acked=None, title="No helmet", zone="Dock apron"):
    return {
        "_id": ObjectId(),
        "title": title,
        "severity": severity,
        "risk_score": {"critical": 80, "high": 60, "medium": 40, "low": 20}[severity],
        "zone_name": zone,
        "camera_name": "Loading bay",
        "detected_at": at,
        "acknowledged_at": acked,
        "closed_at": closed,
        "status": "resolved" if closed else "acknowledged" if acked else "open",
    }


async def test_facts_describe_the_shift_end_not_now():
    start, end = ist(2026, 12, 7, 6), ist(2026, 12, 7, 14)
    docs = [
        incident(start + timedelta(hours=1), "critical"),  # open, unacknowledged
        incident(start + timedelta(hours=2), "low", acked=start + timedelta(hours=3)),  # open, acknowledged
        incident(start + timedelta(hours=3), "high", closed=start + timedelta(hours=4)),  # resolved in shift
        # closed after the shift ended: still open at handover
        incident(start + timedelta(hours=7), "medium", closed=end + timedelta(hours=1), zone="Forklift lane"),
        incident(start - timedelta(hours=10), "high"),  # carried over from an earlier shift, still open
        incident(start - timedelta(hours=5), "low", closed=start - timedelta(hours=4)),  # previous shift, closed
        incident(end + timedelta(minutes=5), "critical"),  # next shift: not counted at all
    ]
    fp = incident(start + timedelta(hours=4), "medium", closed=start + timedelta(hours=5))
    fp["status"] = "false_positive"
    await get_db().incidents.insert_many([*docs, fp])
    f = await build_handover_facts(get_db(), start, end, TZ)
    assert f["incidents"] == 5 and f["severe"] == 2
    assert f["by_severity"] == {"critical": 1, "high": 1, "medium": 2, "low": 1}
    assert f["previous_shift_incidents"] == 1
    assert f["closed_in_shift"] == 1 and f["false_positives_in_shift"] == 1
    assert f["open_at_end"] == 4 and f["unacknowledged_at_end"] == 3 and f["severe_open_at_end"] == 2
    assert f["oldest_open_age_s"] == 18 * 3600
    assert [i["severity"] for i in f["open_items"]] == ["critical", "high", "medium", "low"]
    assert f["open_items"][0]["detected_label"] == "Mon 07:00" and f["open_items"][0]["acknowledged"] is False
    assert f["hotspots"][0] == {"zone": "Dock apron", "camera": "Loading bay", "incidents": 4, "severe": 2}

    out = template_handover(f, "Shift Mon 07 Dec 2026, 06:00 to 14:00")
    text = narrative_text(out)
    assert find_mismatches(text, allowed_numbers(narrative_facts(f), "Shift Mon 07 Dec 2026, 06:00 to 14:00")) == []
    assert "4 incidents are still open at handover, 3 of them not yet acknowledged" in out["summary"]
    assert out["recommendations"][0] == "Acknowledge the 3 unacknowledged incidents first."
    assert "18.0 hours" in text


async def test_template_on_a_seeded_week_never_mismatches():
    since = ist(2026, 11, 23, 6)
    incidents, _ = generate(ZONES, since - timedelta(days=1), since + timedelta(days=7), TZ, OFFICER, seed=3)
    await get_db().incidents.insert_many(incidents)
    shift = since
    checked = 0
    while shift < since + timedelta(days=2):
        end = shift + timedelta(hours=8)
        f = await build_handover_facts(get_db(), shift, end, TZ)
        label = shift_label(shift, end, TZ)
        out, v = await write_narrative(None, narrative_facts(f), label, template=template_handover)
        assert v["source"] == "template" and v["mismatches"] == [], (label, v)
        checked += v["numbers_checked"]
        shift = end
    assert checked > 30


async def test_ids_are_not_allowed_numbers():
    f = {"open_items": [{"id": "123456789012345678901234", "title": "x"}]}
    assert 123456789012345678901234 not in allowed_numbers(narrative_facts(f))


async def test_llm_handover_is_validated():
    start, end = ist(2026, 12, 7, 6), ist(2026, 12, 7, 14)
    await get_db().incidents.insert_many([incident(start + timedelta(hours=1), "critical")])
    f = narrative_facts(await build_handover_facts(get_db(), start, end, TZ))
    bad = {"summary": "Two critical incidents, 2 open.", "highlights": [], "recommendations": []}
    good = {"summary": "1 critical incident is still open.", "highlights": [], "recommendations": ["Check Dock apron."]}
    llm = rag_fakes.ScriptedLLM(rag_fakes.text(json.dumps(bad)), rag_fakes.text(json.dumps(good)))
    out, v = await write_narrative(llm, f, "Shift", prompt=PROMPT, template=template_handover)
    assert out == good and v["attempts"][0]["mismatches"] == ["2"]
    assert "shift handover" in llm.calls[0][0][0]["content"]


async def test_schedule_writes_one_summary_per_shift(monkeypatch):
    monkeypatch.setattr(get_settings(), "shift_starts", "06:00,14:00,22:00")
    monkeypatch.setattr(get_settings(), "site_timezone", TZ)
    db = get_db()
    now = ist(2026, 12, 7, 14, 3)
    hid = await ensure_scheduled(db, now)
    assert hid is not None
    assert await ensure_scheduled(db, now + timedelta(minutes=5)) is None  # same shift: nothing new
    doc = await db.handovers.find_one({"_id": ObjectId(hid)})
    assert doc["status"] == "ready" and doc["source"] == "schedule"
    assert doc["shift_label"] == "Shift Mon 07 Dec 2026, 06:00 to 14:00"
    assert doc["validation"]["mismatches"] == [] and doc["narrative"]["summary"].endswith("Nothing is open at handover.")
    assert await ensure_scheduled(db, ist(2026, 12, 7, 22, 1)) is not None  # next shift ended
    assert await db.handovers.count_documents({"source": "schedule"}) == 2


async def test_handover_api(client):
    _, officer = await auth_headers(client, Role.OFFICER)
    _, manager = await auth_headers(client, Role.MANAGER)
    await get_db().incidents.insert_one(incident(datetime.now(UTC) - timedelta(minutes=10), "critical"))
    r = await client.post("/api/v1/handovers", headers=officer, json={"shift": "current"})
    assert r.status_code == 202, r.text
    hid = r.json()["id"]
    h = (await client.get(f"/api/v1/handovers/{hid}", headers=officer)).json()  # jobs run inline in tests
    assert h["status"] == "ready" and h["source"] == "manual" and "so far" in h["shift_label"]
    assert h["facts"]["open_at_end"] >= 1 and h["validation"]["mismatches"] == []
    assert h["facts"]["open_items"][0]["id"]

    prev = await client.post("/api/v1/handovers", headers=manager, json={})
    assert prev.status_code == 202 and "so far" not in prev.json()["shift_label"]
    listed = (await client.get("/api/v1/handovers", headers=officer)).json()
    assert {x["id"] for x in listed} == {hid, prev.json()["id"]} and listed[0]["id"] == hid  # newest shift first

    r = await client.post(f"/api/v1/handovers/{hid}/receive", headers=manager, json={"note": "  Will check the dock  "})
    assert r.status_code == 200 and r.json()["received_note"] == "Will check the dock" and r.json()["received_by_name"]
    again = await client.post(f"/api/v1/handovers/{hid}/receive", headers=officer, json={})
    assert again.status_code == 409
    assert await get_db().audit_logs.count_documents({"action": {"$in": ["handover.create", "handover.receive"]}}) == 3

    assert (await client.post("/api/v1/handovers", headers=officer, json={"shift": "tomorrow"})).status_code == 422
    assert (await client.post(f"/api/v1/handovers/{hid}/receive", headers=officer, json={"note": "x" * 501})).status_code == 422
    assert (await client.get(f"/api/v1/handovers/{ObjectId()}", headers=officer)).status_code == 404
    assert (await client.get("/api/v1/handovers")).status_code == 401
