async def test_liveness(client):
    r = await client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert "x-request-id" in r.headers


async def test_readiness_reports_dependencies(client):
    r = await client.get("/api/v1/health/ready")
    assert r.status_code == 200
    assert r.json()["checks"] == {"mongo": "ok", "redis": "ok"}


async def test_unknown_route_uses_error_format(client):
    r = await client.get("/api/v1/does-not-exist")
    assert r.status_code == 404
    body = r.json()
    assert body["error"]["code"] == "not_found"
    assert body["error"]["request_id"]
