from app.core.database import get_db
from app.models.user import Role
from tests.conftest import PASSWORD, login, make_user


async def test_officer_cannot_list_users(client):
    user = await make_user(Role.OFFICER)
    token = await login(client, user["email"])
    r = await client.get("/api/v1/users", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "forbidden"


async def test_manager_cannot_create_users(client):
    user = await make_user(Role.MANAGER)
    token = await login(client, user["email"])
    r = await client.post(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {token}"},
        json={"email": "x@example.com", "name": "X", "password": "Passw0rd1"},
    )
    assert r.status_code == 403


async def test_admin_creates_and_lists_users(client, admin):
    _, headers = admin
    r = await client.post(
        "/api/v1/users",
        headers=headers,
        json={"email": "New@Example.com", "name": "  New Person ", "role": "manager", "password": "Passw0rd1"},
    )
    assert r.status_code == 201, r.text
    created = r.json()
    assert created["email"] == "new@example.com"
    assert created["name"] == "New Person"
    assert created["role"] == "manager"
    assert await get_db().audit_logs.count_documents({"action": "user.create"}) == 1

    r = await client.get("/api/v1/users?role=manager", headers=headers)
    body = r.json()
    assert body["total"] == 1 and body["items"][0]["id"] == created["id"]


async def test_duplicate_email_conflict(client, admin):
    _, headers = admin
    payload = {"email": "dup@example.com", "name": "Dup", "password": "Passw0rd1"}
    assert (await client.post("/api/v1/users", headers=headers, json=payload)).status_code == 201
    r = await client.post("/api/v1/users", headers=headers, json=payload)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "conflict"


async def test_weak_password_rejected(client, admin):
    _, headers = admin
    r = await client.post("/api/v1/users", headers=headers, json={"email": "w@example.com", "name": "W", "password": "password"})
    assert r.status_code == 422


async def test_pagination_search_and_sort(client, admin):
    _, headers = admin
    for i in range(5):
        await make_user(Role.OFFICER, email=f"worker{i}@site.com")
    r = await client.get("/api/v1/users?q=worker&page=2&page_size=2&sort=email", headers=headers)
    body = r.json()
    assert body["total"] == 5
    assert body["page"] == 2
    assert [u["email"] for u in body["items"]] == ["worker2@site.com", "worker3@site.com"]


async def test_search_input_is_not_regex(client, admin):
    _, headers = admin
    r = await client.get("/api/v1/users?q=.*", headers=headers)
    assert r.status_code == 200
    assert r.json()["total"] == 0


async def test_get_user_bad_id_is_404(client, admin):
    _, headers = admin
    r = await client.get("/api/v1/users/not-an-id", headers=headers)
    assert r.status_code == 404


async def test_update_user_role_and_password_revokes_sessions(client, admin):
    _, headers = admin
    target = await make_user(Role.OFFICER)
    await login(client, target["email"])
    target_cookie = client.cookies.get("sv_refresh")

    r = await client.patch(f"/api/v1/users/{target['_id']}", headers=headers, json={"role": "manager", "password": "Changed123"})
    assert r.status_code == 200
    assert r.json()["role"] == "manager"
    log = await get_db().audit_logs.find_one({"action": "user.update"})
    assert log["changes"]["before"]["role"] == "officer"
    assert log["changes"]["after"]["role"] == "manager"
    assert "password_hash" not in str(log)

    client.cookies.set("sv_refresh", target_cookie, path="/api/v1/auth")
    assert (await client.post("/api/v1/auth/refresh")).status_code == 401
    r = await client.post("/api/v1/auth/login", json={"email": target["email"], "password": PASSWORD})
    assert r.status_code == 401


async def test_admin_cannot_demote_self(client, admin):
    user, headers = admin
    r = await client.patch(f"/api/v1/users/{user['_id']}", headers=headers, json={"role": "officer"})
    assert r.status_code == 403


async def test_last_admin_cannot_be_deactivated_by_other_admin(client, admin):
    first, headers = admin
    second = await make_user(Role.ADMIN)
    # Deactivating the second admin is fine because the first stays active.
    r = await client.delete(f"/api/v1/users/{second['_id']}", headers=headers)
    assert r.status_code == 200
    assert r.json()["is_active"] is False
    # Now first is the only active admin; it cannot be demoted by anyone, including itself.
    r = await client.patch(f"/api/v1/users/{first['_id']}", headers=headers, json={"is_active": False})
    assert r.status_code == 403


async def test_deactivated_user_token_stops_working(client, admin):
    _, headers = admin
    target = await make_user(Role.OFFICER)
    token = await login(client, target["email"])
    r = await client.delete(f"/api/v1/users/{target['_id']}", headers=headers)
    assert r.status_code == 200
    r = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


async def test_empty_update_is_noop(client, admin):
    _, headers = admin
    target = await make_user(Role.OFFICER)
    r = await client.patch(f"/api/v1/users/{target['_id']}", headers=headers, json={})
    assert r.status_code == 200
    assert await get_db().audit_logs.count_documents({"action": "user.update"}) == 0
