"""Health checks: liveness (process is up) and readiness (dependencies reachable)."""

import asyncio

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.database import get_db
from app.core.redis import get_redis

router = APIRouter(tags=["system"])


@router.get("/health", summary="Liveness check")
async def health() -> dict[str, str]:
    return {"status": "ok", "app": get_settings().app_name}


async def _check(coro) -> str:  # type: ignore[no-untyped-def]
    try:
        await asyncio.wait_for(coro, timeout=2)
        return "ok"
    except Exception as exc:  # noqa: BLE001 - we report any failure as "down"
        return f"down: {type(exc).__name__}"


@router.get("/health/ready", summary="Readiness check (Mongo, Redis)")
async def ready() -> JSONResponse:
    checks = {
        "mongo": await _check(get_db().command("ping")),
        "redis": await _check(get_redis().ping()),
    }
    ok = all(v == "ok" for v in checks.values())
    return JSONResponse({"status": "ok" if ok else "degraded", "checks": checks}, status_code=200 if ok else 503)
