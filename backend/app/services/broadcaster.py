"""Relays incident events from Redis pub/sub to connected WebSocket clients.

One subscriber task per API process (started on the first connection). Every
signed-in role sees every alert, so there is no per-user filtering yet.

Latency: the first time an `incident.created` event is sent, we compute
frame-captured -> sent-on-socket and push it onto a capped Redis list
(`metrics:alert_latency_ms`), which `/incidents/latency` summarises. The same
number is stored on the incident (`delivery.latency_ms`).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from datetime import UTC, datetime
from typing import Any

from bson import ObjectId

from app.core.database import get_db
from app.core.logging import get_logger
from app.core.redis import get_redis
from app.ml.keys import ALERT_LATENCY_KEEP, ALERT_LATENCY_KEY, INCIDENT_CHANNEL

log = get_logger(__name__)


class Broadcaster:
    def __init__(self) -> None:
        self.clients: set[Any] = set()
        self._task: asyncio.Task | None = None

    def ensure_started(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._listen(), name="incident-broadcaster")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._task
            self._task = None

    def add(self, ws: Any) -> None:
        self.clients.add(ws)
        self.ensure_started()

    def remove(self, ws: Any) -> None:
        self.clients.discard(ws)

    async def _listen(self) -> None:
        while True:
            pubsub = get_redis().pubsub(ignore_subscribe_messages=True)
            try:
                await pubsub.subscribe(INCIDENT_CHANNEL)
                async for msg in pubsub.listen():
                    if msg and msg.get("type") == "message":
                        await self.handle(msg["data"])
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - Redis restart: wait and resubscribe
                log.exception("broadcaster_error")
                await asyncio.sleep(1.0)
            finally:
                with contextlib.suppress(Exception):
                    await pubsub.aclose()

    async def handle(self, raw: str | bytes) -> int:
        """Send one event to every client. Returns how many received it."""
        text = raw.decode() if isinstance(raw, bytes) else raw
        sent = 0
        for ws in list(self.clients):
            try:
                await ws.send_text(text)
                sent += 1
            except Exception:  # noqa: BLE001 - client went away
                self.clients.discard(ws)
        try:
            event = json.loads(text)
        except ValueError:
            return sent
        if event.get("type") == "incident.created" and sent:
            await self._record_latency(event)
        return sent

    async def _record_latency(self, event: dict) -> None:
        inc = event.get("incident") or {}
        detected = inc.get("detected_at")
        if not detected:
            return
        now = datetime.now(UTC)
        latency_ms = round((now - datetime.fromisoformat(detected)).total_seconds() * 1000, 1)
        redis = get_redis()
        await redis.lpush(ALERT_LATENCY_KEY, latency_ms)
        await redis.ltrim(ALERT_LATENCY_KEY, 0, ALERT_LATENCY_KEEP - 1)
        await get_db().incidents.update_one(
            {"_id": ObjectId(inc["id"]), "delivery": None},
            {"$set": {"delivery": {"latency_ms": latency_ms, "delivered_at": now}}},
        )
        log.info("alert_delivered", incident=inc["id"], latency_ms=latency_ms, under_1s=latency_ms < 1000)


broadcaster = Broadcaster()
