"""Reports: the number validator, the LLM retry and template fallback, the PDF, and the API."""

import io
import json
from datetime import UTC, date, datetime, timedelta

import pytest
from bson import ObjectId
from pypdf import PdfReader

from app.core.database import get_db
from app.models.user import Role
from app.rag.llm import LLMError, set_llm
from app.reports.facts import build_facts, report_period
from app.reports.narrative import allowed_numbers, find_mismatches, template_narrative, write_narrative
from app.reports.render import render_html, trend_bars
from app.scripts.seed_demo_week import DemoZone, generate
from tests import rag_fakes
from tests.conftest import auth_headers

TZ = "Asia/Kolkata"
CAM_A, CAM_B = ObjectId(), ObjectId()
OFFICER = {"_id": ObjectId(), "name": "Owen Officer"}
ZONES = [
    DemoZone(ObjectId(), "Dock apron", "ppe_required", 4, ["helmet", "vest"], 0.84, CAM_A, "Loading bay"),
    DemoZone(ObjectId(), "Forklift lane", "restricted", 5, [], None, CAM_A, "Loading bay"),
    DemoZone(ObjectId(), "Picking aisle", "ppe_required", 2, ["helmet", "vest", "mask"], 0.91, CAM_B, "Aisle"),
]
WEEK_DAY = date(2026, 11, 25)  # a Wednesday; the report covers Mon 23 to Sun 29 Nov


@pytest.fixture(autouse=True)
def no_llm():
    set_llm(None)
    yield
    from app.rag.llm import reset_llm

    reset_llm()


async def seed() -> None:
    db = get_db()
    since, until, _ = report_period("weekly", WEEK_DAY, TZ)
    incidents, buckets = generate(ZONES, since - timedelta(days=7), until + timedelta(days=1), TZ, OFFICER, seed=5)
    await db.incidents.insert_many(incidents)
    await db.compliance.insert_many(buckets)


def test_report_periods():
    since, until, label = report_period("weekly", WEEK_DAY, TZ)
    assert since == datetime(2026, 11, 22, 18, 30, tzinfo=UTC) and until == datetime(2026, 11, 29, 18, 30, tzinfo=UTC)
    assert label == "Week of 23 November 2026 to 29 November 2026"
    since, until, label = report_period("daily", WEEK_DAY, "UTC")
    assert (since, until) == (datetime(2026, 11, 25, tzinfo=UTC), datetime(2026, 11, 26, tzinfo=UTC))
    assert label == "Wednesday 25 November 2026"


def test_validator_accepts_fact_numbers_and_their_formats():
    facts = {"kpis": {"incidents": 1234, "compliance": 0.8612, "mtta_s": 150.0, "mtta_n": 7}, "label": "Week 48"}
    allowed = allowed_numbers(facts, "23 November 2026")
    ok = "There were 1,234 incidents, compliance was 86.1% (86%), acknowledged in 2.5 minutes, week 48, 23 November 2026."
    assert find_mismatches(ok, allowed) == []
    assert find_mismatches("There were 1,240 incidents and compliance rose by 4.2%.", allowed) == ["1,240", "4.2"]
    # Counts ending in _n are not ratios: 7 is fine, 700 is not.
    assert find_mismatches("7 acknowledged, 700 total", allowed) == ["700"]


async def test_llm_narrative_passes_first_time():
    facts = {"kpis": {"incidents": 12, "severe": 3}}
    narrative = {"summary": "12 incidents, 3 severe.", "highlights": ["Mostly helmets."], "recommendations": ["Brief crews."]}
    llm = rag_fakes.ScriptedLLM(rag_fakes.text("Here you go: " + json.dumps(narrative)))
    out, v = await write_narrative(llm, facts, "Week")
    assert out == narrative
    assert v["source"] == "llm" and v["model"] == "fake-llm" and v["mismatches"] == [] and v["numbers_checked"] == 2
    assert '"incidents": 12' in llm.calls[0][0][0]["content"]


async def test_llm_gets_one_retry_with_the_bad_numbers():
    facts = {"kpis": {"incidents": 12}}
    bad = {"summary": "13 incidents.", "highlights": [], "recommendations": []}
    good = {"summary": "12 incidents.", "highlights": [], "recommendations": []}
    llm = rag_fakes.ScriptedLLM(rag_fakes.text(json.dumps(bad)), rag_fakes.text(json.dumps(good)))
    out, v = await write_narrative(llm, facts, "Week")
    assert out == good and v["source"] == "llm" and v["mismatches"] == []
    assert v["attempts"][0]["mismatches"] == ["13"]
    assert "13" in llm.calls[1][0][-1]["content"]


async def seeded_facts() -> dict:
    await seed()
    since, until, _ = report_period("weekly", WEEK_DAY, TZ)
    return await build_facts(get_db(), since, until, TZ)


@pytest.mark.parametrize(
    "replies",
    [
        [json.dumps({"summary": "999 incidents."}), json.dumps({"summary": "998 incidents."})],  # wrong twice
        ["no json here"],
        [LLMError("down")],
        None,  # no key
    ],
)
async def test_fallback_template_has_zero_mismatches(replies):
    facts = await seeded_facts()
    label = "Week of 23 November 2026 to 29 November 2026"
    llm = (
        None
        if replies is None
        else rag_fakes.ScriptedLLM(*[r if isinstance(r, Exception) else rag_fakes.text(r) for r in replies])
    )
    out, v = await write_narrative(llm, facts, label)
    assert v["source"] == "template" and v["mismatches"] == [] and v["numbers_checked"] > 3
    assert out == template_narrative(facts, label)
    assert f"{facts['kpis']['incidents']} incidents" in out["summary"]
    assert facts["top_zone"]["zone"] in " ".join(out["highlights"])


async def test_facts_match_the_analytics_numbers():
    facts = await seeded_facts()
    since, until, _ = report_period("weekly", WEEK_DAY, TZ)
    n = await get_db().incidents.count_documents({"detected_at": {"$gte": since, "$lt": until}})
    assert facts["kpis"]["incidents"] == n and n > 20
    assert sum(p["total"] for p in facts["trend"]) == n and len(facts["trend"]) == 7
    assert facts["trend"][0]["label"] == "Mon 23 Nov"
    assert facts["top_zone"]["incidents"] == max(z["incidents"] for z in facts["zones"])
    bars = trend_bars(facts["trend"])
    assert len(bars) == 7 and all(b["segs"] or b["total"] == 0 for b in bars)
    assert trend_bars([]) == []


async def test_html_escapes_user_text():
    since, until, _ = report_period("daily", WEEK_DAY, "UTC")
    facts = await build_facts(get_db(), since, until, "UTC")  # an empty day
    facts["zones"] = [{"zone": "<script>x</script>", "camera": "c", "incidents": 0}]
    report = {
        "title": "Weekly",
        "period_label": "W",
        "tz": "UTC",
        "facts": facts,
        "generated_label": "now",
        "narrative": template_narrative(facts, "W"),
        "validation": {"source": "template", "mismatches": [], "numbers_checked": 3},
    }
    html = render_html(report)
    assert "<script>x</script>" not in html and "&lt;script&gt;" in html


# ---- API ----------------------------------------------------------------------------------------


async def test_weekly_report_end_to_end(client):
    await seed()
    _, h = await auth_headers(client, Role.MANAGER)
    r = await client.post("/api/v1/reports", headers=h, json={"kind": "weekly", "day": str(WEEK_DAY), "tz": TZ})
    assert r.status_code == 202, r.text
    rid = r.json()["id"]
    rep = (await client.get(f"/api/v1/reports/{rid}", headers=h)).json()  # jobs run inline in tests
    assert rep["status"] == "ready", rep.get("error")
    assert rep["title"] == "Weekly safety report" and rep["has_pdf"] and rep["mismatches"] == 0
    assert rep["narrative_source"] == "template" and rep["period_label"].startswith("Week of 23 November")
    assert [x["id"] for x in (await client.get("/api/v1/reports", headers=h)).json()] == [rid]

    token = h["Authorization"].split()[1]
    pdf = await client.get(f"/api/v1/reports/{rid}/pdf", params={"token": token})
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    assert "safevision-weekly-2026-11-23.pdf" in pdf.headers["content-disposition"]
    text = "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf.content)).pages)
    stored = await get_db().reports.find_one({"_id": ObjectId(rid)})
    assert "Weekly safety report" in text and str(stored["facts"]["kpis"]["incidents"]) in text
    assert "demo" in text.lower()  # the demo-data notice is printed
    assert "0 mismatches" in text or "No mismatches" in text
    assert await get_db().audit_logs.count_documents({"action": "report.create"}) == 1


async def test_report_with_llm_records_the_model(client):
    _, h = await auth_headers(client, Role.ADMIN)
    narrative = {"summary": "A quiet day with 0 incidents.", "highlights": [], "recommendations": ["Keep it up."]}
    set_llm(rag_fakes.ScriptedLLM(rag_fakes.text(json.dumps(narrative))))
    r = await client.post("/api/v1/reports", headers=h, json={"kind": "daily", "day": "2026-11-25"})
    rep = (await client.get(f"/api/v1/reports/{r.json()['id']}", headers=h)).json()
    assert rep["status"] == "ready" and rep["narrative_source"] == "llm" and rep["validation"]["model"] == "fake-llm"
    assert rep["narrative"]["summary"] == narrative["summary"]


async def test_report_rbac_and_validation(client):
    _, officer = await auth_headers(client, Role.OFFICER)
    _, h = await auth_headers(client, Role.MANAGER)
    body = {"kind": "daily", "day": "2026-11-25"}
    assert (await client.post("/api/v1/reports", headers=officer, json=body)).status_code == 403
    assert (await client.get("/api/v1/reports", headers=officer)).status_code == 403
    future = str((datetime.now(UTC) + timedelta(days=3)).date())
    r = await client.post("/api/v1/reports", headers=h, json={"kind": "daily", "day": future})
    assert r.status_code == 422 and r.json()["error"]["details"][0]["field"] == "day"
    assert (await client.post("/api/v1/reports", headers=h, json={**body, "tz": "Nowhere/City"})).status_code == 422
    assert (await client.post("/api/v1/reports", headers=h, json={**body, "kind": "yearly"})).status_code == 422
    assert (await client.get(f"/api/v1/reports/{ObjectId()}", headers=h)).status_code == 404
    rid = (await client.post("/api/v1/reports", headers=h, json=body)).json()["id"]
    officer_token = officer["Authorization"].split()[1]
    assert (await client.get(f"/api/v1/reports/{rid}/pdf", params={"token": officer_token})).status_code == 403
    token = h["Authorization"].split()[1]
    assert (await client.get(f"/api/v1/reports/{ObjectId()}/pdf", params={"token": token})).status_code == 404


async def test_failed_report_is_visible(client, monkeypatch):
    import app.reports.service as service

    async def boom(*a, **k):
        raise RuntimeError("database went away")

    monkeypatch.setattr(service, "build_facts", boom)
    _, h = await auth_headers(client, Role.MANAGER)
    rid = (await client.post("/api/v1/reports", headers=h, json={"kind": "daily", "day": "2026-11-25"})).json()["id"]
    rep = (await client.get(f"/api/v1/reports/{rid}", headers=h)).json()
    assert rep["status"] == "failed" and "database went away" in rep["error"] and not rep["has_pdf"]


# ---- numbers bound to named facts -----------------------------------------------------------------


def test_placeholders_are_filled_from_the_facts():
    from app.reports.narrative import fill_placeholders

    facts = {"kpis": {"incidents": 1234, "compliance": 0.8612, "mtta_s": 150.0}, "violations": [{"incidents": 7}]}
    text, bad, n = fill_placeholders(
        "{kpis.incidents} incidents, compliance {pct:kpis.compliance}, acknowledged in {min:kpis.mtta_s}; "
        "top violation {violations[0].incidents}; {kpis.nope} {violations[3].incidents}",
        facts,
    )
    assert text.startswith("1,234 incidents, compliance 86.1%, acknowledged in 2.5 minutes; top violation 7;")
    assert bad == ["{kpis.nope}", "{violations[3].incidents}"] and n == 4


async def test_llm_placeholders_bind_numbers_and_unknown_ones_get_a_retry():
    facts = {"open_at_end": 3, "closed_in_shift": 5}
    bad = {"summary": "{open_count} incidents are open.", "highlights": [], "recommendations": []}
    good = {"summary": "{open_at_end} open, {closed_in_shift} resolved.", "highlights": [], "recommendations": []}
    llm = rag_fakes.ScriptedLLM(rag_fakes.text(json.dumps(bad)), rag_fakes.text(json.dumps(good)))
    out, v = await write_narrative(llm, facts, "Shift")
    assert out["summary"] == "3 open, 5 resolved."
    assert v["source"] == "llm" and v["numbers_bound"] == 2 and v["attempts"][0]["mismatches"] == ["{open_count}"]
    assert "placeholder" in llm.calls[0][0][0]["content"] and "{open_count}" in llm.calls[1][0][-1]["content"]
