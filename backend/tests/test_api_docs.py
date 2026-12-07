"""docs/api.md must match the live OpenAPI document (regenerate with python -m app.scripts.export_openapi)."""

from app.scripts.export_openapi import ROOT, build, markdown


def test_api_reference_is_up_to_date():
    current = (ROOT / "docs" / "api.md").read_text()
    assert current == markdown(build()), "docs/api.md is stale: run python -m app.scripts.export_openapi"
