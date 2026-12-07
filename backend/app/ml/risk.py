"""Risk score for an incident: 0-100 with a breakdown of what contributed.

    score = 100 × Σ weight_i × value_i      (every value_i is scaled to 0..1)

| Factor        | Weight | Value                                                         |
| ------------- | -----: | ------------------------------------------------------------- |
| Hazard        |   0.35 | How dangerous the violation is (fall 1.0 ... missing boots 0.4) |
| Zone          |   0.25 | Zone criticality 1-5 mapped to 0..1 (no zone: 0.5)              |
| Repeat        |   0.15 | Same violation on this camera in the last 24 h, capped at 5    |
| Confidence    |   0.15 | Detector confidence of the evidence box                       |
| Persistence   |   0.10 | How long the violation was seen before the alert, capped at 10 s |

Severity bands: critical ≥ 75, high ≥ 55, medium ≥ 35, low below that.
The formula is deliberately simple and fully shown in the UI, so an officer can
see why an alert is "high" and argue with it.
"""

from dataclasses import asdict, dataclass

HAZARD = {
    "fall": 1.0,
    "near_miss": 0.9,
    "restricted_zone": 0.85,
    "no_helmet": 0.8,
    "no_vest": 0.6,
    "no_goggle": 0.5,
    "no_mask": 0.5,
    "no_gloves": 0.4,
    "no_boots": 0.4,
}
WEIGHTS = {"hazard": 0.35, "zone": 0.25, "repeat": 0.15, "confidence": 0.15, "persistence": 0.10}
BANDS = [(75, "critical"), (55, "high"), (35, "medium"), (0, "low")]
REPEAT_CAP = 5
PERSISTENCE_CAP_S = 10.0


@dataclass
class RiskFactor:
    name: str
    label: str
    value: float  # 0..1
    weight: float
    contribution: float  # points out of 100
    detail: str


def severity_for(score: int) -> str:
    return next(name for floor, name in BANDS if score >= floor)


def compute_risk(
    violation: str,
    zone_criticality: int | None,
    confidence: float,
    persistence_s: float,
    repeats_24h: int,
    weights: dict[str, float] | None = None,
) -> dict:
    """`weights` overrides WEIGHTS (from the Settings page); they must add up to 1."""
    w = {**WEIGHTS, **(weights or {})}
    hazard = HAZARD.get(violation, 0.5)
    zone = 0.5 if zone_criticality is None else (min(max(zone_criticality, 1), 5) - 1) / 4
    repeat = min(repeats_24h, REPEAT_CAP) / REPEAT_CAP
    conf = min(max(confidence, 0.0), 1.0)
    persist = min(max(persistence_s, 0.0), PERSISTENCE_CAP_S) / PERSISTENCE_CAP_S
    rows = [
        ("hazard", "Hazard", hazard, f"{violation.replace('_', ' ')} is rated {hazard:.2f} of 1"),
        (
            "zone",
            "Zone criticality",
            zone,
            "No zone: neutral 0.5" if zone_criticality is None else f"Zone criticality {zone_criticality} of 5",
        ),
        ("repeat", "Repeat violations", repeat, f"{repeats_24h} earlier on this camera in 24 h (counts up to {REPEAT_CAP})"),
        ("confidence", "Detector confidence", conf, f"Model confidence {conf:.0%}"),
        ("persistence", "Persistence", persist, f"Seen for {persistence_s:.1f} s before the alert"),
    ]
    factors = [
        RiskFactor(name, label, round(value, 3), w[name], round(100 * w[name] * value, 1), detail)
        for name, label, value, detail in rows
    ]
    score = round(sum(f.contribution for f in factors))
    return {"score": score, "severity": severity_for(score), "factors": [asdict(f) for f in factors]}
