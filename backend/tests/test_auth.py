import re

from app.core.database import get_db
from app.models.user import Role
from tests.conftest import PASSWORD, login, make_user


async def test_login_success_sets_refresh_cookie(client):
    user = await make_user(Role.OFFICER)
    r = await client.post("/api/v1/auth/login", json={"email": user["email"], "password": PASSWORD})
    assert r.status_code == 200
    body = r.json()
    assert body["access_token"]
    assert body["user"]["email"] == user["email"]
    assert "password_hash" not in body["user"]
    cookie = r.headers["set-cookie"]
    assert "sv_refresh=" in cookie and "HttpOnly" in cookie and "Path=/api/v1/auth" in cookie
    assert await get_db().audit_logs.count_documents({"action": "auth.login"}) == 1


async def test_login_email_is_case_insensitive(client):
    user = await make_user(Role.OFFICER, email="mixed@example.com")
    r = await client.post("/api/v1/auth/login", json={"email": "MIXED@example.com", "password": PASSWORD})
    assert r.status_code == 200, user


async def test_login_wrong_password(client):
    user = await make_user()
    r = await client.post("/api/v1/auth/login", json={"email": user["email"], "password": "nope"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "invalid_credentials"


async def test_login_unknown_email_same_error(client):
    r = await client.post("/api/v1/auth/login", json={"email": "ghost@example.com", "password": "x"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "invalid_credentials"


async def test_login_inactive_user(client):
    user = await make_user()
    await get_db().users.update_one({"_id": user["_id"]}, {"$set": {"is_active": False}})
    r = await client.post("/api/v1/auth/login", json={"email": user["email"], "password": PASSWORD})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "account_disabled"


async def test_login_rate_limited_per_email(client):
    user = await make_user()
    for _ in range(5):
        await client.post("/api/v1/auth/login", json={"email": user["email"], "password": "bad"})
    r = await client.post("/api/v1/auth/login", json={"email": user["email"], "password": PASSWORD})
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "rate_limited"
    assert int(r.headers["retry-after"]) >= 1


async def test_login_validation_error_format(client):
    r = await client.post("/api/v1/auth/login", json={"email": "not-an-email"})
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "validation_error"
    fields = {d["field"] for d in err["details"]}
    assert {"email", "password"} <= fields


async def test_me_requires_token(client):
    r = await client.get("/api/v1/auth/me")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "not_authenticated"


async def test_me_with_token(client):
    user = await make_user(Role.MANAGER)
    token = await login(client, user["email"])
    r = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["role"] == "manager"


async def test_me_rejects_garbage_token(client):
    r = await client.get("/api/v1/auth/me", headers={"Authorization": "Bearer garbage"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "invalid_token"


async def test_update_me_preferences_and_tour(client):
    user = await make_user()
    token = await login(client, user["email"])
    r = await client.patch(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
        json={"tour_completed": True, "notification_prefs": {"sound": False, "email": True, "min_severity": "high"}},
    )
    assert r.status_code == 200
    assert r.json()["tour_completed"] is True
    assert r.json()["notification_prefs"]["min_severity"] == "high"


async def test_refresh_rotates_and_old_token_is_rejected(client):
    user = await make_user()
    await login(client, user["email"])
    old_cookie = client.cookies.get("sv_refresh")
    r = await client.post("/api/v1/auth/refresh")
    assert r.status_code == 200
    new_cookie = client.cookies.get("sv_refresh")
    assert new_cookie and new_cookie != old_cookie

    # Replaying the old refresh token fails and revokes the new one too (theft detection).
    client.cookies.set("sv_refresh", old_cookie, path="/api/v1/auth")
    r = await client.post("/api/v1/auth/refresh")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "refresh_revoked"
    client.cookies.set("sv_refresh", new_cookie, path="/api/v1/auth")
    r = await client.post("/api/v1/auth/refresh")
    assert r.status_code == 401


async def test_refresh_without_cookie(client):
    r = await client.post("/api/v1/auth/refresh")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "no_refresh_token"


async def test_logout_revokes_refresh(client):
    user = await make_user()
    await login(client, user["email"])
    cookie = client.cookies.get("sv_refresh")
    r = await client.post("/api/v1/auth/logout")
    assert r.status_code == 204
    client.cookies.set("sv_refresh", cookie, path="/api/v1/auth")
    r = await client.post("/api/v1/auth/refresh")
    assert r.status_code == 401


async def test_password_reset_flow(client, caplog, capsys):
    user = await make_user()
    r = await client.post("/api/v1/auth/forgot-password", json={"email": user["email"]})
    assert r.status_code == 202
    out = capsys.readouterr().out
    match = re.search(r"reset-password\?token=([\w-]+)", out)
    assert match, "reset link should be logged in dev"
    token = match.group(1)

    r = await client.post("/api/v1/auth/reset-password", json={"token": token, "password": "NewPass123"})
    assert r.status_code == 204
    # Token is single use.
    r = await client.post("/api/v1/auth/reset-password", json={"token": token, "password": "NewPass456"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "invalid_reset_token"
    # New password works, old one does not.
    r = await client.post("/api/v1/auth/login", json={"email": user["email"], "password": PASSWORD})
    assert r.status_code == 401
    await login(client, user["email"], "NewPass123")


async def test_forgot_password_unknown_email_still_202(client):
    r = await client.post("/api/v1/auth/forgot-password", json={"email": "nobody@example.com"})
    assert r.status_code == 202


async def test_reset_password_rejects_weak_password(client):
    r = await client.post("/api/v1/auth/reset-password", json={"token": "x" * 20, "password": "short"})
    assert r.status_code == 422


async def test_change_password(client):
    user = await make_user()
    token = await login(client, user["email"])
    headers = {"Authorization": f"Bearer {token}"}
    r = await client.post(
        "/api/v1/auth/change-password", headers=headers, json={"current_password": "wrong", "new_password": "Another123"}
    )
    assert r.status_code == 401
    r = await client.post(
        "/api/v1/auth/change-password", headers=headers, json={"current_password": PASSWORD, "new_password": "Another123"}
    )
    assert r.status_code == 204
    await login(client, user["email"], "Another123")
