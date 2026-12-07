"""Incident schemas (collection: `incidents`).

Status flow:   open -> acknowledged -> resolved
               open | acknowledged -> false_positive
               resolved | false_positive -> open   (reopen; managers and admins)
"""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.common import PyObjectId


class IncidentStatus(StrEnum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"
    FALSE_POSITIVE = "false_positive"


class Severity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Rule(StrEnum):
    MISSING_PPE = "missing_ppe"
    RESTRICTED_ZONE = "restricted_zone"
    FALL = "fall"


class Action(StrEnum):
    ACKNOWLEDGE = "acknowledge"
    RESOLVE = "resolve"
    FALSE_POSITIVE = "false_positive"
    REOPEN = "reopen"


class RiskFactor(BaseModel):
    name: str
    label: str
    value: float
    weight: float
    contribution: float
    detail: str


class Risk(BaseModel):
    score: int
    severity: Severity
    factors: list[RiskFactor]


class HistoryEntry(BaseModel):
    action: str
    at: datetime
    by: PyObjectId | None = None
    by_name: str | None = None
    note: str | None = None


class Xai(BaseModel):
    method: str
    evidence_share: float
    attention_lift: float
    compute_ms: float


class IncidentSummary(BaseModel):
    """Row in the incidents list."""

    model_config = ConfigDict(populate_by_name=True)

    id: PyObjectId = Field(validation_alias="_id")
    camera_id: PyObjectId
    camera_name: str | None = None
    zone_id: PyObjectId | None = None
    zone_name: str | None = None
    rule: Rule
    violation: str
    title: str
    severity: Severity
    risk_score: int
    status: IncidentStatus
    confidence: float
    detected_at: datetime
    last_seen: datetime | None = None
    sightings: int = 1
    has_heatmap: bool = False


class IncidentOut(IncidentSummary):
    zone_type: str | None = None
    track_id: int | None = None
    bbox: list[float]
    person_bbox: list[float] | None = None
    risk: Risk
    first_seen: datetime
    created_at: datetime
    updated_at: datetime
    rule_trace: list[str]
    model_version: str
    xai: Xai | None = None
    timings: dict = Field(default_factory=dict)
    delivery: dict | None = None
    history: list[HistoryEntry]


class IncidentActionIn(BaseModel):
    action: Action
    note: str | None = Field(None, max_length=500)

    @field_validator("note")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        v = (v or "").strip()
        return v or None


class OpenCounts(BaseModel):
    total: int
    by_severity: dict[Severity, int]
    today: int


class LatencyStats(BaseModel):
    samples: int
    p50_ms: float | None
    p95_ms: float | None
    max_ms: float | None
    under_1s_share: float | None
