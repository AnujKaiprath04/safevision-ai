from app.core.database import get_db
from app.models.user import Role
from tests.conftest import auth_headers

TRIANGLE = [[0.1, 0.1], [0.6, 0.1], [0.35, 0.6]]


async def camera(client, headers):
    r = await client.post(
        "/api/v1/cameras",
        headers=headers,
        json={"name": "Bay 3", "source_type": "http", "source_uri": "http://phone.local:8080/video"},
    )
    return r.json()["id"]


async def test_create_list_update_delete_zone(client, admin):
    _, headers = admin
    cid = await camera(client, headers)
    r = await client.post(
        f"/api/v1/cameras/{cid}/zones",
        headers=headers,
        json={"name": " Crane area ", "polygon": TRIANGLE, "zone_type": "restricted", "criticality": 5, "required_ppe": []},
    )
    assert r.status_code == 201, r.text
    zone = r.json()
    assert zone["name"] == "Crane area" and zone["camera_id"] == cid and zone["criticality"] == 5

    r = await client.get(f"/api/v1/cameras/{cid}/zones", headers=headers)
    assert [z["id"] for z in r.json()] == [zone["id"]]

    r = await client.patch(f"/api/v1/zones/{zone['id']}", headers=headers, json={"criticality": 2, "active": False})
    assert r.json()["criticality"] == 2 and r.json()["active"] is False

    r = await client.delete(f"/api/v1/zones/{zone['id']}", headers=headers)
    assert r.status_code == 204
    actions = [a["action"] async for a in get_db().audit_logs.find({"entity_type": "zone"})]
    assert actions == ["zone.create", "zone.update", "zone.delete"]


async def test_zone_defaults_and_dedup(client, admin):
    _, headers = admin
    cid = await camera(client, headers)
    r = await client.post(
        f"/api/v1/cameras/{cid}/zones",
        headers=headers,
        json={"name": "Z", "polygon": TRIANGLE, "required_ppe": ["helmet", "helmet", "vest"]},
    )
    body = r.json()
    assert body["zone_type"] == "ppe_required" and body["required_ppe"] == ["helmet", "vest"]


async def test_polygon_validation(client, admin):
    _, headers = admin
    cid = await camera(client, headers)
    bad = {
        "too few points": [[0.1, 0.1], [0.2, 0.2]],
        "outside frame": [[0.1, 0.1], [1.2, 0.1], [0.5, 0.5]],
        "crosses itself": [[0.1, 0.1], [0.9, 0.9], [0.9, 0.1], [0.1, 0.9]],
        "too small": [[0.1, 0.1], [0.11, 0.1], [0.1, 0.11]],
    }
    for label, poly in bad.items():
        r = await client.post(f"/api/v1/cameras/{cid}/zones", headers=headers, json={"name": "Z", "polygon": poly})
        assert r.status_code == 422, label
    r = await client.patch("/api/v1/zones/64b000000000000000000000", headers=headers, json={"polygon": bad["crosses itself"]})
    assert r.status_code == 422


async def test_officer_reads_but_cannot_edit_zones(client, admin):
    _, admin_headers = admin
    cid = await camera(client, admin_headers)
    _, headers = await auth_headers(client, Role.OFFICER)
    assert (await client.get(f"/api/v1/cameras/{cid}/zones", headers=headers)).status_code == 200
    r = await client.post(f"/api/v1/cameras/{cid}/zones", headers=headers, json={"name": "Z", "polygon": TRIANGLE})
    assert r.status_code == 403


async def test_zone_on_missing_camera(client, admin):
    _, headers = admin
    r = await client.post(
        "/api/v1/cameras/64b000000000000000000000/zones", headers=headers, json={"name": "Z", "polygon": TRIANGLE}
    )
    assert r.status_code == 404
