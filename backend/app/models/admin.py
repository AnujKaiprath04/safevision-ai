"""Settings, model list and audit log schemas."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.common import PyObjectId


class RiskWeightsPatch(BaseModel):
    hazard: float | None = Field(None, ge=0, le=1)
    zone: float | None = Field(None, ge=0, le=1)
    repeat: float | None = Field(None, ge=0, le=1)
    confidence: float | None = Field(None, ge=0, le=1)
    persistence: float | None = Field(None, ge=0, le=1)


class SettingsPatch(BaseModel):
    """Send only what changes."""

    model_config = ConfigDict(extra="forbid")

    detect_confidence: float | None = Field(None, ge=0.05, le=0.95)
    alert_min_confidence: float | None = Field(None, ge=0.05, le=0.99)
    rule_window_frames: int | None = Field(None, ge=1, le=60)
    rule_min_hits: int | None = Field(None, ge=1, le=60)
    alert_cooldown_seconds: float | None = Field(None, ge=0, le=3600)
    near_miss_distance: float | None = Field(None, ge=0, le=5)
    near_miss_depth_check: bool | None = None
    enable_heatmaps: bool | None = None
    active_model: str | None = Field(None, min_length=1, max_length=100, pattern=r"^[\w.\-]+\.pt$")
    risk_weights: RiskWeightsPatch | None = None


class SettingsOut(BaseModel):
    detect_confidence: float
    alert_min_confidence: float
    rule_window_frames: int
    rule_min_hits: int
    alert_cooldown_seconds: float
    near_miss_distance: float
    near_miss_depth_check: bool
    enable_heatmaps: bool
    active_model: str
    risk_weights: dict[str, float]
    version: int
    updated_at: datetime | None = None
    updated_by_name: str | None = None
    defaults: dict[str, Any]


class ModelMetrics(BaseModel):
    precision: float | None = None
    recall: float | None = None
    map50: float | None = None
    map50_95: float | None = None
    latency_ms: float | None = None
    epochs: int | None = None


class ModelOut(BaseModel):
    file: str
    size_mb: float
    label: str
    metrics: ModelMetrics
    source: str | None = None
    active: bool = False


class AuditLogOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: PyObjectId = Field(validation_alias="_id")
    ts: datetime
    actor_id: PyObjectId | None = None
    actor_email: str | None = None
    action: str
    entity_type: str
    entity_id: str | None = None
    changes: dict[str, Any] | None = None
    ip: str | None = None


# ---- video analysis ------------------------------------------------------------------------------


class VideoJobOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: PyObjectId = Field(validation_alias="_id")
    title: str
    filename: str
    size: int
    status: str  # queued | running | done | failed | cancelled
    progress: int = 0
    required_ppe: list[str]
    sample_fps: float
    duration_s: float | None = None
    native_fps: float | None = None
    frames_total: int | None = None
    frames_done: int | None = None
    findings_count: int = 0
    by_violation: dict[str, int] = Field(default_factory=dict)
    by_severity: dict[str, int] = Field(default_factory=dict)
    processing_s: float | None = None
    speed: float | None = None
    model: str | None = None
    error: str | None = None
    cancel_requested: bool = False
    created_by_name: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None


class TimelinePoint(BaseModel):
    t: int
    people: int
    violations: dict[str, int]


class Timeline(BaseModel):
    step_s: int
    points: list[TimelinePoint]


class VideoFindingOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: PyObjectId = Field(validation_alias="_id")
    rule: str
    rule_label: str
    violation: str
    title: str
    t_start: float
    t_alert: float
    t_end: float
    confidence: float
    risk_score: int
    severity: str
    risk: dict[str, Any]
    rule_trace: list[str]
    sightings: int
    bbox: list[float]


class FeedbackStats(BaseModel):
    total: int = Field(description="Incidents marked false positive (and not reopened)")
    with_frame: int = Field(description="Of those, how many kept a clean frame, so they can be used for retraining")
    by_violation: dict[str, int]
    last_at: datetime | None = None
