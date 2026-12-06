"""Safety Copilot: cited answers, the count tool, retrieval-only mode, the API, documents and chat history."""

import io
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from bson import ObjectId

from app.core.database import get_db
from app.models.user import Role
from app.rag import copilot
from app.rag.copilot import cited_numbers, count_incidents, period_range, strip_invalid_citations
from app.rag.llm import GroqLLM, LLMError, set_llm
from tests import rag_fakes
from tests.conftest import auth_headers

SOP = Path(__file__).resolve().parents[1] / "demo" / "knowledge" / "site-safety-sop.pdf"
NOW = datetime.now(UTC)


@pytest.fixture(autouse=True)
def rag():
    store = rag_fakes.install()
    yield store
    rag_fakes.uninstall()


async def seed_incidents() -> list[dict]:
    """Last 7 days: helmet violations Dock apron 2, Picking aisle 1, plus one vest. One older helmet violation."""
    rows = [
        ("no_helmet", "Dock apron", "Loading bay", 1),
        ("no_helmet", "Dock apron", "Loading bay", 2),
        ("no_helmet", "Dock apron", "Loading bay", 240),  # 10 days ago
        ("no_helmet", "Picking aisle", "Warehouse", 3),
        ("no_vest", "Dock apron", "Loading bay", 4),
    ]
    docs = [
        {
            "_id": ObjectId(),
            "title": v.replace("_", " "),
            "violation": v,
            "zone_name": z,
            "camera_name": c,
            "camera_id": ObjectId(),
            "rule": "missing_ppe",
            "risk_score": 70,
            "confidence": 0.8,
            "severity": "high",
            "status": "open",
            "detected_at": NOW - timedelta(hours=h),
            "demo": True,
        }
        for v, z, c, h in rows
    ]
    await get_db().incidents.insert_many(docs)
    return docs


async def upload_sop(client, headers) -> dict:
    files = {"file": ("site-safety-sop.pdf", SOP.read_bytes(), "application/pdf")}
    r = await client.post("/api/v1/documents", headers=headers, files=files, data={"title": "Site SOP"})
    assert r.status_code == 201, r.text
    return r.json()


# ---- pure helpers -------------------------------------------------------------------------------


def test_citation_helpers():
    assert cited_numbers("A [1]. B [2, 3]. C [9]. D [1]", {1, 2, 3}) == [1, 2, 3]
    assert strip_invalid_citations("A [1]. B [2, 9]. C [9].", {1, 2}) == "A [1]. B [2]. C ."


def test_period_range_last_week_is_previous_monday_to_monday():
    now = datetime(2026, 12, 6, 6, 0, tzinfo=UTC)  # Sunday 11:30 in Kolkata
    since, until = period_range("last_week", "Asia/Kolkata", now)
    assert since == datetime(2026, 11, 22, 18, 30, tzinfo=UTC)  # Mon 23 Nov 00:00 IST
    assert until == datetime(2026, 11, 29, 18, 30, tzinfo=UTC)  # Mon 30 Nov 00:00 IST
    assert period_range("all_time", "UTC", now)[0] is None
    assert period_range("nonsense", "UTC", now)[0] == now - timedelta(days=7)


async def test_count_tool_matches_direct_counts():
    await seed_incidents()
    db = get_db()
    r = await count_incidents(db, {"group_by": "zone", "violation": "no_helmet", "period": "last_7_days"}, "UTC")
    assert r["rows"] == [{"group": "Dock apron", "count": 2}, {"group": "Picking aisle", "count": 1}]
    assert r["total"] == 3 and r["includes_demo_incidents"] == 3
    r = await count_incidents(db, {"group_by": "none", "period": "all_time"}, "UTC")
    assert r["rows"] == [{"group": "all", "count": 5}]
    r = await count_incidents(db, {"group_by": "day", "zone_name": "Dock apron", "period": "last_30_days"}, "UTC")
    assert r["total"] == 4
    r = await count_incidents(db, {"group_by": "none", "violation": "fall", "period": "today"}, "UTC")
    assert r["total"] == 0


# ---- answering ----------------------------------------------------------------------------------


async def test_retrieval_only_without_llm(client):
    _, h = await auth_headers(client, Role.MANAGER)
    await upload_sop(client, h)
    r = await client.post("/api/v1/copilot/chat", headers=h, json={"message": "What does the SOP say about helmets?"})
    assert r.status_code == 200, r.text
    m = r.json()["message"]
    assert m["mode"] == "retrieval_only" and "GROQ_API_KEY" in m["content"]
    assert m["sources"] and m["cited"] and all(s["kind"] == "document" for s in m["sources"])
    s = m["sources"][0]
    assert s["url"].startswith("/api/v1/documents/") and f"#page={s['page']}" in s["url"]


async def test_demo_question_uses_count_tool_and_cites_sop(client):
    """The Phase 5 demo: 'Which zone had the most helmet violations ... and what does the SOP say?'"""
    _, h = await auth_headers(client, Role.MANAGER)
    await upload_sop(client, h)
    await seed_incidents()

    def final(messages):
        tool_msg = json.loads(messages[-1]["content"])
        top = tool_msg["rows"][0]
        n = tool_msg["source_number"]
        user = messages[-3]["content"]
        sop_n = next(int(line[1]) for line in user.splitlines() if line.startswith("[") and "SOP" in line)
        return rag_fakes.text(
            f"{top['group']} had the most helmet violations ({top['count']}) [{n}]. The SOP requires helmets [{sop_n}] [42]."
        )

    llm = rag_fakes.ScriptedLLM(
        rag_fakes.tool_call({"group_by": "zone", "violation": "no_helmet", "period": "last_7_days"}), final
    )
    set_llm(llm)
    r = await client.post(
        "/api/v1/copilot/chat",
        headers=h,
        json={"message": "Which zone had the most helmet violations last week and what does the SOP say?", "tz": "Asia/Kolkata"},
    )
    assert r.status_code == 200, r.text
    m = r.json()["message"]
    assert m["mode"] == "llm" and m["model"] == "fake-llm"
    assert m["content"].startswith("Dock apron had the most helmet violations (2)")
    assert "[42]" not in m["content"]  # an invalid citation is removed
    query = next(s for s in m["sources"] if s["kind"] == "query")
    assert query["n"] in m["cited"] and "Dock apron: 2" in query["snippet"]
    qs = parse_qs(urlparse(query["url"]).query)
    assert qs["violation"] == ["no_helmet"] and qs["status"] == ["all"] and "since" in qs and "until" in qs
    assert m["tool_calls"][0]["total"] == 3
    # The tool was offered, and the system prompt states today's date in the user's time zone.
    assert llm.calls[0][1][0]["function"]["name"] == "count_incidents"
    assert "Asia/Kolkata" in llm.calls[0][0][0]["content"]

    # Every cited source opens: the query link (the Alerts page maps status=all to no filter) lists the counted incidents ...
    r2 = await client.get(
        "/api/v1/incidents", headers=h, params={k: v[0] for k, v in qs.items() if k != "status"} | {"zone": "Dock apron"}
    )
    assert r2.status_code == 200 and r2.json()["total"] == 2
    # ... and the document link serves the PDF.
    doc = next(s for s in m["sources"] if s["kind"] == "document")
    token = h["Authorization"].split()[1]
    r3 = await client.get(doc["url"].split("#")[0], params={"token": token})
    assert r3.status_code == 200 and r3.content.startswith(b"%PDF")


async def test_tool_errors_and_round_limit(client):
    _, h = await auth_headers(client, Role.OFFICER)
    llm = rag_fakes.ScriptedLLM(
        rag_fakes.tool_call({}, name="drop_database"),
        {"content": None, "tool_calls": [{"id": "c2", "name": "count_incidents", "arguments": "not json"}]},
        rag_fakes.tool_call({"group_by": "none", "period": "today"}, "c3"),
        rag_fakes.text("Nothing found [1]."),
    )
    set_llm(llm)
    r = await client.post("/api/v1/copilot/chat", headers=h, json={"message": "how many today"})
    assert r.status_code == 200, r.text
    m = r.json()["message"]
    assert [t.get("error", "") != "" for t in m["tool_calls"]] == [True, True, False]
    assert llm.calls[-1][1] is None  # after 3 tool rounds the model must answer
    assert m["cited"] == [1] and m["sources"][0]["kind"] == "query"


async def test_llm_failures_are_503(client):
    _, h = await auth_headers(client, Role.OFFICER)
    set_llm(rag_fakes.ScriptedLLM(LLMError("The language model is unavailable right now.")))
    r = await client.post("/api/v1/copilot/chat", headers=h, json={"message": "hello there"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "llm_unavailable"
    set_llm(rag_fakes.ScriptedLLM(rag_fakes.text("   ")))
    r = await client.post("/api/v1/copilot/chat", headers=h, json={"message": "hello there"})
    assert r.status_code == 503


async def test_retrieval_failure_still_answers(client, monkeypatch):
    _, h = await auth_headers(client, Role.OFFICER)

    def boom(*a, **k):
        raise RuntimeError("model download failed")

    monkeypatch.setattr(copilot, "retrieve", boom)
    r = await client.post("/api/v1/copilot/chat", headers=h, json={"message": "what is the helmet rule"})
    assert r.status_code == 200 and r.json()["message"]["sources"] == []


async def test_history_is_sent_and_sessions_are_private(client):
    _, h = await auth_headers(client, Role.OFFICER)
    _, other = await auth_headers(client, Role.OFFICER)
    llm = rag_fakes.ScriptedLLM(rag_fakes.text("First."), rag_fakes.text("Second."))
    set_llm(llm)
    r = await client.post("/api/v1/copilot/chat", headers=h, json={"message": "first question"})
    sid = r.json()["session_id"]
    r = await client.post("/api/v1/copilot/chat", headers=h, json={"message": "follow up", "session_id": sid})
    assert r.json()["session_id"] == sid
    roles = [m["role"] for m in llm.calls[1][0]]
    assert roles == ["system", "user", "assistant", "user"]

    r = await client.get("/api/v1/copilot/sessions", headers=h)
    assert [(s["id"], s["message_count"], s["title"]) for s in r.json()] == [(sid, 4, "first question")]
    assert (await client.get(f"/api/v1/copilot/sessions/{sid}", headers=h)).json()["messages"][3]["content"] == "Second."
    # Another user can't see, continue or delete it.
    assert (await client.get("/api/v1/copilot/sessions", headers=other)).json() == []
    assert (await client.get(f"/api/v1/copilot/sessions/{sid}", headers=other)).status_code == 404
    r = await client.post("/api/v1/copilot/chat", headers=other, json={"message": "hijack", "session_id": sid})
    assert r.status_code == 404
    assert (await client.delete(f"/api/v1/copilot/sessions/{sid}", headers=other)).status_code == 404
    assert (await client.delete(f"/api/v1/copilot/sessions/{sid}", headers=h)).status_code == 204
    assert (await client.delete(f"/api/v1/copilot/sessions/{sid}", headers=h)).status_code == 404


async def test_chat_validation_and_rate_limit(client):
    _, h = await auth_headers(client, Role.OFFICER)
    assert (await client.post("/api/v1/copilot/chat", headers=h, json={"message": "  a "})).status_code == 422
    assert (await client.post("/api/v1/copilot/chat", headers=h, json={"message": "x" * 1001})).status_code == 422
    r = await client.post("/api/v1/copilot/chat", headers=h, json={"message": "hello", "tz": "Mars/Base"})
    assert r.status_code == 422 and r.json()["error"]["details"][0]["field"] == "tz"
    assert (await client.post("/api/v1/copilot/chat", json={"message": "hello"})).status_code == 401
    codes = [(await client.post("/api/v1/copilot/chat", headers=h, json={"message": "hello"})).status_code for _ in range(13)]
    assert codes[:12] == [200] * 12 and codes[12] == 429


# ---- documents ----------------------------------------------------------------------------------


async def test_document_lifecycle_and_rbac(client, rag):
    _, officer = await auth_headers(client, Role.OFFICER)
    _, h = await auth_headers(client, Role.MANAGER)
    files = {"file": ("sop.pdf", SOP.read_bytes(), "application/pdf")}
    assert (await client.post("/api/v1/documents", headers=officer, files=files)).status_code == 403

    doc = await upload_sop(client, h)
    assert doc["status"] in {"queued", "ready"}
    listed = (await client.get("/api/v1/documents", headers=officer)).json()
    assert listed[0]["status"] == "ready" and listed[0]["pages"] == 3 and listed[0]["title"] == "Site SOP"
    assert rag.count({"doc_id": doc["id"]}) == listed[0]["chunks"]
    audit = await get_db().audit_logs.find_one({"action": "document.upload"})
    assert audit and audit["entity_id"] == doc["id"]

    status = (await client.get("/api/v1/copilot/status", headers=officer)).json()
    assert status == {"llm": False, "model": None, "documents": 1, "indexed_chunks": listed[0]["chunks"]}

    r = await client.post(f"/api/v1/documents/{doc['id']}/reindex", headers=h)
    assert r.status_code == 200
    assert (await client.post(f"/api/v1/documents/{ObjectId()}/reindex", headers=h)).status_code == 404

    assert (await client.get(f"/api/v1/documents/{doc['id']}/file")).status_code == 401
    assert (await client.delete(f"/api/v1/documents/{doc['id']}", headers=officer)).status_code == 403
    assert (await client.delete(f"/api/v1/documents/{doc['id']}", headers=h)).status_code == 204
    assert rag.count({"doc_id": doc["id"]}) == 0
    assert (await client.delete(f"/api/v1/documents/{doc['id']}", headers=h)).status_code == 404
    token = h["Authorization"].split()[1]
    assert (await client.get(f"/api/v1/documents/{doc['id']}/file", params={"token": token})).status_code == 404


@pytest.mark.parametrize(
    ("name", "content", "code"),
    [
        ("notes.docx", b"PK\x03\x04", "unsupported_file"),
        ("fake.pdf", b"<html>not a pdf</html>", "unsupported_file"),
        ("binary.txt", b"\x00\x01\x02\xff\xfe", "unsupported_file"),
        ("empty.md", b"", "empty_file"),
    ],
)
async def test_document_upload_validation(client, name, content, code):
    _, h = await auth_headers(client, Role.ADMIN)
    r = await client.post("/api/v1/documents", headers=h, files={"file": (name, io.BytesIO(content), "application/octet-stream")})
    assert r.status_code == 400 and r.json()["error"]["code"] == code
    assert await get_db().documents.count_documents({}) == 0


async def test_markdown_upload_gets_a_title_from_the_filename(client):
    _, h = await auth_headers(client, Role.ADMIN)
    files = {"file": ("ladder_safety-rules.md", b"# Ladders\n\nThree points of contact.", "text/markdown")}
    r = await client.post("/api/v1/documents", headers=h, files=files)
    assert r.status_code == 201 and r.json()["title"] == "ladder safety rules"
    token = h["Authorization"].split()[1]
    f = await client.get(f"/api/v1/documents/{r.json()['id']}/file", params={"token": token})
    assert f.status_code == 200 and f.headers["content-type"].startswith("text/markdown")


# ---- Groq adapter -------------------------------------------------------------------------------


class _Completions:
    def __init__(self, fail_models):
        self.fail_models = fail_models
        self.models = []

    async def create(self, **kwargs):
        from types import SimpleNamespace as NS

        self.models.append(kwargs["model"])
        if kwargs["model"] in self.fail_models:
            raise RuntimeError("model decommissioned")
        call = NS(id="c1", function=NS(name="count_incidents", arguments="{}"))
        return NS(choices=[NS(message=NS(content="hi", tool_calls=[call] if kwargs.get("tools") else None))])


async def test_groq_adapter_falls_back_then_fails():
    from types import SimpleNamespace as NS

    llm = GroqLLM("key", "big", "small", 5)
    llm.client = NS(chat=NS(completions=_Completions({"big"})))
    out = await llm.chat([{"role": "user", "content": "x"}], tools=[{"type": "function"}])
    assert out["tool_calls"][0]["name"] == "count_incidents" and llm.model_used == "small"
    assert llm.client.chat.completions.models == ["big", "small"]
    llm.client = NS(chat=NS(completions=_Completions({"big", "small"})))
    with pytest.raises(LLMError):
        await llm.chat([{"role": "user", "content": "x"}])


def test_get_llm_needs_a_key(monkeypatch):
    from app.core.config import get_settings
    from app.rag.llm import get_llm, reset_llm

    reset_llm()
    assert get_llm() is None
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test")
    get_settings.cache_clear()
    try:
        llm = get_llm()
        assert isinstance(llm, GroqLLM) and llm.model == "openai/gpt-oss-120b" and llm.fallback == "openai/gpt-oss-20b"
    finally:
        monkeypatch.delenv("GROQ_API_KEY")
        get_settings.cache_clear()
