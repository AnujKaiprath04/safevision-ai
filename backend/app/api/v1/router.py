"""Collects every v1 router under /api/v1."""

from fastapi import APIRouter

from app.api.v1 import (
    admin,
    analytics,
    auth,
    cameras,
    copilot,
    handovers,
    health,
    incidents,
    reports,
    users,
    video_jobs,
    zones,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(cameras.router)
api_router.include_router(zones.router)
api_router.include_router(incidents.router)
api_router.include_router(analytics.router)
api_router.include_router(copilot.router)
api_router.include_router(reports.router)
api_router.include_router(handovers.router)
api_router.include_router(admin.router)
api_router.include_router(video_jobs.router)
