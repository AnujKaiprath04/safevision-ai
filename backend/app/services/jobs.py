"""Hand work to the Celery worker. With CELERY_EAGER=true (tests, tiny setups) it runs in a thread instead."""

from __future__ import annotations

import asyncio
from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger

log = get_logger(__name__)


async def enqueue(task: str, *args: Any) -> None:
    from app.workers import tasks

    if get_settings().celery_eager:
        fn = getattr(tasks, task)
        await asyncio.to_thread(fn, *args)
        return
    from app.workers.celery_app import celery

    await asyncio.to_thread(celery.send_task, f"app.workers.tasks.{task}", args=list(args))
    log.info("job_enqueued", task=task)
