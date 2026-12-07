"""Celery application.

Run the worker (with the beat scheduler embedded, so one container is enough):

    celery -A app.workers.celery_app worker -B --loglevel=info --concurrency=2
"""

from celery import Celery

from app.core.config import get_settings

s = get_settings()
celery = Celery("safevision", broker=s.redis_url, backend=s.redis_url, include=["app.workers.tasks"])
celery.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_time_limit=15 * 60,
    result_expires=3600,
    task_always_eager=s.celery_eager,
    beat_schedule={
        # New and updated incidents become searchable by the Copilot within about a minute.
        "index-incidents": {"task": "app.workers.tasks.index_incidents", "schedule": 60.0},
    },
)
