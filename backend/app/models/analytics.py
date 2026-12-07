"""Analytics response schemas (see app/services/analytics_service.py for the definitions)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class Range(BaseModel):
    since: datetime
    until: datetime
    tz: str
    camera_id: str | None = None


class Kpis(BaseModel):
    range: Range
    incidents: int
    incidents_previous: int
    by_severity: dict[str, int]
    severe: int
    open_now: int
    incidents_today: int
    compliance: float | None
    compliance_previous: float | None
    person_frames: int
    mtta_s: float | None
    mtta_n: int
    mttr_s: float | None
    mttr_n: int
    false_positive_rate: float | None
    reviewed: int
    demo_incidents: int


class TrendPoint(BaseModel):
    start: datetime
    critical: int
    high: int
    medium: int
    low: int
    total: int
    compliance: float | None
    person_frames: int


class Trends(BaseModel):
    range: Range
    unit: Literal["hour", "day"]
    points: list[TrendPoint]


class HeatmapRow(BaseModel):
    zone_id: str | None
    zone_name: str
    camera_name: str | None
    hours: list[int]
    total: int


class Heatmap(BaseModel):
    range: Range
    rows: list[HeatmapRow]
    max: int


class CameraStats(BaseModel):
    camera_id: str
    camera_name: str
    location: str | None = None
    incidents: int
    severe: int
    open: int
    false_positive_rate: float | None
    mtta_s: float | None
    mttr_s: float | None
    compliance: float | None


class CameraComparison(BaseModel):
    range: Range
    cameras: list[CameraStats]


class ViolationStats(BaseModel):
    violation: str
    label: str
    rule: str
    incidents: int
    false_positive_rate: float | None
    avg_risk: float


class ViolationBreakdown(BaseModel):
    range: Range
    violations: list[ViolationStats]
