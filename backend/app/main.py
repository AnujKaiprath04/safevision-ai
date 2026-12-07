"""SafeVision AI API entry point.

Run locally:  uvicorn app.main:app --reload
OpenAPI docs: http://localhost:8000/docs
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.database import close_client, ensure_indexes, get_db
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.middleware import RequestContextMiddleware
from app.core.redis import close_redis
from app.services.broadcaster import broadcaster

log = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    s = get_settings()
    await ensure_indexes(get_db())
    log.info("startup", environment=s.environment)
    yield
    await broadcaster.stop()
    await close_client()
    await close_redis()
    log.info("shutdown")


def create_app() -> FastAPI:
    s = get_settings()
    configure_logging(s.log_level, json_logs=s.is_production)
    app = FastAPI(
        title="SafeVision AI API",
        version="0.1.0",
        description="Real-time, explainable workplace safety monitoring.",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url=f"{s.api_prefix}/openapi.json",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.cors_origin_list,  # locked to known frontends, never "*"
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Retry-After"],
    )
    app.add_middleware(RequestContextMiddleware)
    register_exception_handlers(app)
    app.include_router(api_router, prefix=s.api_prefix)
    return app


app = create_app()
