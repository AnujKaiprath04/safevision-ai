"""Celery tasks. Each one is a thin wrapper so the real work stays testable without Celery."""

from __future__ import annotations

import asyncio
from typing import Any

from pymongo import AsyncMongoClient, MongoClient

from app.core.config import get_settings
from app.rag import indexing
from app.workers.celery_app import celery


def _sync_db() -> Any:
    s = get_settings()
    return MongoClient(s.mongo_uri, tz_aware=True)[s.mongo_db]


@celery.task(name="app.workers.tasks.index_document", max_retries=2)
def index_document(doc_id: str) -> int:
    db = _sync_db()
    try:
        return indexing.index_document(db, doc_id)
    finally:
        db.client.close()


@celery.task(name="app.workers.tasks.index_incidents")
def index_incidents() -> int:
    db = _sync_db()
    try:
        return indexing.index_incidents(db)
    finally:
        db.client.close()


@celery.task(name="app.workers.tasks.generate_report")
def generate_report(report_id: str) -> str:
    from app.reports.service import run_report

    async def main() -> str:
        s = get_settings()
        client: AsyncMongoClient = AsyncMongoClient(s.mongo_uri, tz_aware=True)
        try:
            return await run_report(client[s.mongo_db], report_id)
        finally:
            await client.close()

    return asyncio.run(main())


def _run_async(fn: Any, *args: Any) -> Any:
    async def main() -> Any:
        s = get_settings()
        client: AsyncMongoClient = AsyncMongoClient(s.mongo_uri, tz_aware=True)
        try:
            return await fn(client[s.mongo_db], *args)
        finally:
            await client.close()

    return asyncio.run(main())


@celery.task(name="app.workers.tasks.generate_handover")
def generate_handover(handover_id: str) -> str:
    from app.reports.handover import run_handover

    return _run_async(run_handover, handover_id)


@celery.task(name="app.workers.tasks.handover_due")
def handover_due() -> str | None:
    from app.reports.handover import ensure_scheduled

    return _run_async(ensure_scheduled)


@celery.task(name="app.workers.tasks.analyze_video")
def analyze_video(job_id: str) -> str:
    """Runs on the `video` queue, served by the vision image (it has PyTorch)."""
    from app.ml.video import run_job

    db = _sync_db()
    try:
        return run_job(db, job_id)
    finally:
        db.client.close()
