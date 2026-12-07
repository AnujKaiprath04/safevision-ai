"""Celery application.

Run the worker (with the beat scheduler embedded, so one container is enough):

    celery -A app.workers.celery_app worker -B --loglevel=info --concurrency=2

Offline video analysis needs PyTorch, so it goes to its own `video` queue, served by a worker built
from the vision image (see docker-compose.yml):

    celery -A app.workers.celery_app worker -Q video --concurrency=1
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
    task_routes={"app.workers.tasks.analyze_video": {"queue": "video"}},
    task_annotations={"app.workers.tasks.analyze_video": {"time_limit": 4 * 3600, "soft_time_limit": 4 * 3600 - 60}},
    beat_schedule={
        # New and updated incidents become searchable by the Copilot within about a minute.
        "index-incidents": {"task": "app.workers.tasks.index_incidents", "schedule": 60.0},
        # Shift handover: write the summary of the shift that just ended (once per shift).
        "handover-due": {"task": "app.workers.tasks.handover_due", "schedule": 300.0},
    },
)
