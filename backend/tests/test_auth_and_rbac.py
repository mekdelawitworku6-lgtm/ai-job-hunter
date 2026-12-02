"""Tests for bootstrap, invite-only onboarding, RBAC, 2FA, rate limiting, and audit logs."""

import pyotp
from httpx import AsyncClient


async def test_bootstrap_invite_and_rbac_flow(client: AsyncClient) -> None:
    status_before = await client.get("/api/v1/auth/bootstrap-status")
    assert status_before.status_code == 200
    assert status_before.json() == {"needs_bootstrap": True}

    # 1. Bootstrap first super admin
    resp = await client.post(
        "/api/v1/auth/bootstrap",
        json={
            "email": "owner@example.com",
            "full_name": "Platform Owner",
            "password": "StrongPassword123!",
        },
    )
    assert resp.status_code == 201
    super_token = resp.json()["access_token"]
    assert resp.json()["user"]["role"] == "super_admin"

    status_after = await client.get("/api/v1/auth/bootstrap-status")
    assert status_after.status_code == 200
    assert status_after.json() == {"needs_bootstrap": False}

    # Second bootstrap must be rejected
    second = await client.post(
        "/api/v1/auth/bootstrap",
        json={
            "email": "hacker@example.com",
            "full_name": "Hacker",
            "password": "StrongPassword123!",
        },
    )
    assert second.status_code == 403

    super_headers = {"Authorization": f"Bearer {super_token}"}

    # 2. Super admin creates an admin and an invite for a normal user
    admin_resp = await client.post(
        "/api/v1/superadmin/admins",
        headers=super_headers,
        json={
            "email": "admin@example.com",
            "full_name": "Ops Admin",
            "password": "AdminPassword123!",
        },
    )
    assert admin_resp.status_code == 201
    assert admin_resp.json()["role"] == "admin"

    invite_resp = await client.post(
        "/api/v1/admin/invitations",
        headers=super_headers,
        json={"email": "alice@example.com", "role": "user"},
    )
    assert invite_resp.status_code == 201
    invite_code = invite_resp.json()["code"]

    # 3. Invited user accepts invite
    accept_resp = await client.post(
        "/api/v1/auth/accept-invite",
        json={
            "code": invite_code,
            "email": "alice@example.com",
            "full_name": "Alice Dev",
            "password": "AlicePassword123!",
        },
    )
    assert accept_resp.status_code == 201
    user_token = accept_resp.json()["access_token"]
    user_headers = {"Authorization": f"Bearer {user_token}"}

    # 4. RBAC enforcement
    assert (await client.get("/api/v1/admin/users", headers=user_headers)).status_code == 403
    assert (await client.get("/api/v1/superadmin/audit-logs", headers=user_headers)).status_code == 403

    # Admin login
    admin_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.com", "password": "AdminPassword123!"},
    )
    assert admin_login.status_code == 200
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    assert (await client.get("/api/v1/admin/users", headers=admin_headers)).status_code == 200
    assert (await client.get("/api/v1/superadmin/audit-logs", headers=admin_headers)).status_code == 403

    # 5. Super admin updates settings & checks audit logs
    settings_put = await client.put(
        "/api/v1/superadmin/settings",
        headers=super_headers,
        json={"daily_ai_limit_per_user": 35},
    )
    assert settings_put.status_code == 200
    assert settings_put.json()["daily_ai_limit_per_user"] == 35

    logs_resp = await client.get("/api/v1/superadmin/audit-logs", headers=super_headers)
    assert logs_resp.status_code == 200
    actions = {item["action"] for item in logs_resp.json()}
    assert {"superadmin_bootstrapped", "admin_created", "invite_created", "invite_accepted"} <= actions


async def test_admin_2fa_and_login_rate_limiting(client: AsyncClient) -> None:
    boot = await client.post(
        "/api/v1/auth/bootstrap",
        json={
            "email": "owner@example.com",
            "full_name": "Owner",
            "password": "StrongPassword123!",
        },
    )
    headers = {"Authorization": f"Bearer {boot.json()['access_token']}"}

    # Enable 2FA
    setup = await client.post("/api/v1/auth/2fa/setup", headers=headers)
    assert setup.status_code == 200
    secret = setup.json()["secret"]
    code = pyotp.TOTP(secret).now()

    enable = await client.post("/api/v1/auth/2fa/enable", headers=headers, json={"code": code})
    assert enable.status_code == 200
    assert enable.json()["totp_enabled"] is True

    # Login without 2FA fails
    no_code = await client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.com", "password": "StrongPassword123!"},
    )
    assert no_code.status_code == 401

    # Login with valid 2FA succeeds
    with_code = await client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.com", "password": "StrongPassword123!", "totp_code": code},
    )
    assert with_code.status_code == 200

    # 5 failed password attempts trigger 429 rate limit
    for _ in range(5):
        fail = await client.post(
            "/api/v1/auth/login",
            json={"email": "owner@example.com", "password": "WrongPassword!"},
        )
        assert fail.status_code == 401

    blocked = await client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.com", "password": "WrongPassword!"},
    )
    assert blocked.status_code == 429
