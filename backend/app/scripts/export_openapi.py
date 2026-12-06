"""Write the API reference: docs/openapi.json (machine-readable) and docs/api.md (one table per area).

    python -m app.scripts.export_openapi

The same OpenAPI document is served live at /docs (Swagger UI) and /openapi.json while the API runs.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
METHODS = ("get", "post", "put", "patch", "delete")


def build() -> dict:
    from app.main import app

    return app.openapi()


def markdown(spec: dict) -> str:
    groups: dict[str, list[tuple[str, str, dict]]] = {}
    for path, item in spec["paths"].items():
        for method in METHODS:
            op = item.get(method)
            if op:
                groups.setdefault((op.get("tags") or ["other"])[0], []).append((method.upper(), path, op))
    lines = [
        "# API reference",
        "",
        f"{spec['info']['title']} {spec['info'].get('version', '')}. Generated from the OpenAPI document by "
        "`python -m app.scripts.export_openapi`; the full schema is in [openapi.json](openapi.json), and a running "
        "API serves interactive docs at `/docs`.",
        "",
        "Authentication: send `Authorization: Bearer <access token>` (from `POST /api/v1/auth/login`). Media URLs "
        "(snapshots, heatmaps, PDFs, videos) take `?token=` instead, so they work in `<img>` and `<video>` tags. "
        'Errors have one shape: `{"error": {"code", "message", "details", "request_id"}}`.',
        "",
    ]
    for tag in sorted(groups):
        lines += [f"## {tag.capitalize()}", "", "| Method | Path | What it does |", "| --- | --- | --- |"]
        for method, path, op in sorted(groups[tag], key=lambda t: (t[1], METHODS.index(t[0].lower()))):
            summary = (op.get("summary") or op.get("operationId") or "").replace("|", "\\|")
            lines.append(f"| {method} | `{path}` | {summary} |")
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    spec = build()
    docs = ROOT / "docs"
    (docs / "openapi.json").write_text(json.dumps(spec, indent=2) + "\n")
    (docs / "api.md").write_text(markdown(spec))
    n = sum(1 for item in spec["paths"].values() for m in METHODS if m in item)
    print(f"wrote docs/openapi.json and docs/api.md ({n} operations)")


if __name__ == "__main__":
    main()
