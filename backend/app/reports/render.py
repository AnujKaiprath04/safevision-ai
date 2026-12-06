"""HTML (Jinja2) -> PDF (WeasyPrint). Charts are inline SVG so the PDF needs no images or network."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

TEMPLATES = Path(__file__).parent / "templates"
_env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(["html"]))

SEV_COLOURS = {"critical": "#b42318", "high": "#c4320a", "medium": "#a15c07", "low": "#2f7d32"}


def _duration(s: float | None) -> str:
    if s is None:
        return "No data"
    return f"{round(s)} s" if s < 60 else f"{s / 60:.1f} min" if s < 3600 else f"{s / 3600:.1f} h"


def _pct(v: float | None, digits: int = 1) -> str:
    return "No data" if v is None else f"{v * 100:.{digits}f}%"


def trend_bars(trend: list[dict[str, Any]], width: int = 640, height: int = 180) -> list[dict[str, Any]]:
    """Pre-computed stacked bar geometry for the template (severity order: critical at the bottom)."""
    if not trend:
        return []
    top = max(1, max(p["total"] for p in trend))
    band = width / len(trend)
    bar_w = min(band * 0.65, 40)
    out = []
    for i, p in enumerate(trend):
        x = i * band + (band - bar_w) / 2
        base = height
        segs = []
        for s in ("critical", "high", "medium", "low"):
            h = p[s] / top * (height - 10)
            if h > 0:
                base -= h
                segs.append({"y": round(base, 1), "h": round(max(h - 1.5, 0.8), 1), "fill": SEV_COLOURS[s]})
        out.append({"x": round(x, 1), "w": round(bar_w, 1), "segs": segs, "label": p["label"], "total": p["total"]})
    return out


def render_html(report: dict[str, Any]) -> str:
    facts = report["facts"]
    return _env.get_template("report.html").render(
        r=report,
        f=facts,
        k=facts["kpis"],
        bars=trend_bars(facts["trend"]),
        sev_colours=SEV_COLOURS,
        pct=_pct,
        duration=_duration,
    )


def render_pdf(report: dict[str, Any]) -> bytes:
    from weasyprint import HTML

    return HTML(string=render_html(report), base_url=str(TEMPLATES)).write_pdf()
