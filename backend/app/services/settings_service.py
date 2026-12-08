"""Runtime settings that admins can change from the UI without a restart.

One MongoDB document (`settings`, `_id: "runtime"`) holds the values that differ from the defaults in
`.env`. The vision worker re-reads it when the API publishes a change, and restarts its cameras with the
new values. Every change is audit-logged with before and after.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.core.config import Settings, get_settings
from app.core.errors import FieldValidationError
from app.ml.risk import WEIGHTS

DOC_ID = "runtime"
RISK_KEYS = tuple(WEIGHTS)


class RiskWeights(BaseModel):
    hazard: float = Field(ge=0, le=1)
    zone: float = Field(ge=0, le=1)
    repeat: float = Field(ge=0, le=1)
    confidence: float = Field(ge=0, le=1)
    persistence: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def _sum_to_one(self) -> RiskWeights:
        total = sum(self.model_dump().values())
        if abs(total - 1.0) > 0.001:
            raise ValueError(f"Risk weights must add up to 1 (they add up to {total:.2f})")
        return self


class RuntimeSettings(BaseModel):
    """Everything on the Settings page. Defaults come from .env."""

    detect_confidence: float = Field(ge=0.05, le=0.95)
    alert_min_confidence: float = Field(ge=0.05, le=0.99)
    rule_window_frames: int = Field(ge=1, le=60)
    rule_min_hits: int = Field(ge=1, le=60)
    alert_cooldown_seconds: float = Field(ge=0, le=3600)
    near_miss_distance: float = Field(ge=0, le=5)
    near_miss_depth_check: bool
    enable_heatmaps: bool
    active_model: str = Field(min_length=1, max_length=100, pattern=r"^[\w.\-]+\.pt$")
    risk_weights: RiskWeights

    @model_validator(mode="after")
    def _hits_fit_window(self) -> RuntimeSettings:
        if self.rule_min_hits > self.rule_window_frames:
            raise ValueError("Sightings needed can't be more than the frames in the window")
        return self


def model_dir(s: Settings | None = None) -> Path:
    return Path((s or get_settings()).model_path).parent


def defaults(s: Settings | None = None) -> dict[str, Any]:
    s = s or get_settings()
    return {
        "detect_confidence": s.detect_confidence,
        "alert_min_confidence": s.alert_min_confidence,
        "rule_window_frames": s.rule_window_frames,
        "rule_min_hits": s.rule_min_hits,
        "alert_cooldown_seconds": s.alert_cooldown_seconds,
        "near_miss_distance": s.near_miss_distance,
        "near_miss_depth_check": s.near_miss_depth_check,
        "enable_heatmaps": s.enable_heatmaps,
        "active_model": Path(s.model_path).name,
        "risk_weights": dict(WEIGHTS),
    }


def merge(doc: dict[str, Any] | None, s: Settings | None = None) -> dict[str, Any]:
    """Defaults overlaid with the stored overrides, plus version metadata."""
    base = defaults(s)
    doc = doc or {}
    values = {k: doc.get(k, v) for k, v in base.items()}
    return {
        **values,
        "version": int(doc.get("version", 0)),
        "updated_at": doc.get("updated_at"),
        "updated_by_name": doc.get("updated_by_name"),
    }


def load_sync(db: Any) -> dict[str, Any]:
    """For the vision worker (sync PyMongo)."""
    return merge(db.settings.find_one({"_id": DOC_ID}))


async def load(db: Any) -> dict[str, Any]:
    return merge(await db.settings.find_one({"_id": DOC_ID}))


def diff(before: dict[str, Any], after: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {k: {"from": before.get(k), "to": v} for k, v in after.items() if before.get(k) != v}


async def update(db: Any, patch: dict[str, Any], actor: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Validate the merged result, store it, return (new settings, changes)."""
    current = await load(db)
    values = {k: current[k] for k in defaults()}
    if "risk_weights" in patch and patch["risk_weights"] is not None:
        patch = {**patch, "risk_weights": {**values["risk_weights"], **patch["risk_weights"]}}
    candidate = {**values, **{k: v for k, v in patch.items() if v is not None}}
    if candidate["rule_min_hits"] > candidate["rule_window_frames"]:
        raise FieldValidationError("rule_min_hits", "Sightings needed can't be more than the frames in the window")
    merged = RuntimeSettings.model_validate(candidate).model_dump()
    if merged["active_model"] not in {m["file"] for m in list_models()}:
        raise FieldValidationError("active_model", "That model file isn't in the weights folder")
    changes = diff(values, merged)
    if not changes:
        return current, {}
    await db.settings.update_one(
        {"_id": DOC_ID},
        {
            "$set": {**merged, "updated_at": datetime.now(UTC), "updated_by": actor["_id"], "updated_by_name": actor.get("name")},
            "$inc": {"version": 1},
        },
        upsert=True,
    )
    return await load(db), changes


def list_models(s: Settings | None = None) -> list[dict[str, Any]]:
    """Weights files in the model folder, with evaluation metrics from models.json when known."""
    folder = model_dir(s)
    registry: dict[str, Any] = {}
    meta = folder / "models.json"
    if meta.is_file():
        try:
            registry = json.loads(meta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            registry = {}
    out = []
    for p in sorted(folder.glob("*.pt")) if folder.is_dir() else []:
        info = registry.get(p.name) or {}
        out.append(
            {
                "file": p.name,
                "size_mb": round(p.stat().st_size / 1_048_576, 1),
                "label": info.get("label") or p.stem,
                "metrics": {k: info.get(k) for k in ("precision", "recall", "map50", "map50_95", "latency_ms", "epochs")},
                "source": info.get("source"),
            }
        )
    return out


def class_names(model_version: str | None, s: Settings | None = None) -> list[str] | None:
    """Class names of a weights file (by stem, as stored on incidents), from models.json."""
    if not model_version:
        return None
    meta = model_dir(s) / "models.json"
    try:
        registry = json.loads(meta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    info = registry.get(f"{model_version}.pt") or registry.get(model_version) or {}
    names = info.get("names")
    return list(names) if isinstance(names, list) else None
