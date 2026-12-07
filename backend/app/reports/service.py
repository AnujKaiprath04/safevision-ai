"""Report jobs: facts -> narrative (validated) -> PDF on disk."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from bson import ObjectId
from pymongo.asynchronous.database import AsyncDatabase

from app.core.logging import get_logger
from app.rag.llm import get_llm
from app.reports.facts import build_facts
from app.reports.narrative import write_narrative
from app.reports.render import render_pdf
from app.services.storage import path_for

log = get_logger(__name__)


async def run_report(db: AsyncDatabase, report_id: str) -> str:
    oid = ObjectId(report_id)
    rep = await db.reports.find_one({"_id": oid})
    if rep is None:
        return "missing"
    await db.reports.update_one({"_id": oid}, {"$set": {"status": "running", "started_at": datetime.now(UTC)}})
    try:
        facts = await build_facts(db, rep["since"], rep["until"], rep["tz"])
        narrative, validation = await write_narrative(get_llm(), facts, rep["period_label"])
        now = datetime.now(UTC)
        doc = {
            **rep,
            "facts": facts,
            "narrative": narrative,
            "validation": validation,
            "generated_label": now.astimezone(ZoneInfo(rep["tz"])).strftime("%d %b %Y %H:%M"),
        }
        key = f"reports/{report_id}.pdf"
        dest = path_for(key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(render_pdf(doc))
        await db.reports.update_one(
            {"_id": oid},
            {
                "$set": {
                    "status": "ready",
                    "facts": facts,
                    "narrative": narrative,
                    "validation": validation,
                    "file_key": key,
                    "finished_at": now,
                    "error": None,
                }
            },
        )
        log.info("report_ready", report=report_id, mismatches=len(validation["mismatches"]), source=validation["source"])
        return "ready"
    except Exception as exc:  # noqa: BLE001 - shown to the user on the reports page
        log.exception("report_failed", report=report_id)
        await db.reports.update_one({"_id": oid}, {"$set": {"status": "failed", "error": str(exc)[:300]}})
        return "failed"


def summary(doc: dict[str, Any]) -> dict[str, Any]:
    v = doc.get("validation") or {}
    return {
        **doc,
        "has_pdf": bool(doc.get("file_key")),
        "mismatches": len(v.get("mismatches", [])) if v else None,
        "narrative_source": v.get("source"),
    }
