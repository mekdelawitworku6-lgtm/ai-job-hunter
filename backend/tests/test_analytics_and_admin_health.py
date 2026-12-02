"""Tests for dashboard analytics overview, admin system health, superadmin AI usage, and CORS."""

from httpx import AsyncClient


async def test_analytics_health_ai_usage_and_cors(client: AsyncClient) -> None:
    # 1. CORS preflight check for Next.js dev origin
    cors_resp = await client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert cors_resp.status_code == 200
    assert cors_resp.headers.get("access-control-allow-origin") == "http://localhost:3000"

    # 2. Bootstrap super admin and invite user
    boot = await client.post(
        "/api/v1/auth/bootstrap",
        json={
            "email": "owner@example.com",
            "full_name": "Owner",
            "password": "StrongPassword123!",
        },
    )
    super_headers = {"Authorization": f"Bearer {boot.json()['access_token']}"}

    inv = await client.post(
        "/api/v1/admin/invitations",
        headers=super_headers,
        json={"email": "alice@example.com", "role": "user"},
    )
    acc = await client.post(
        "/api/v1/auth/accept-invite",
        json={
            "code": inv.json()["code"],
            "email": "alice@example.com",
            "full_name": "Alice",
            "password": "AlicePassword123!",
        },
    )
    user_headers = {"Authorization": f"Bearer {acc.json()['access_token']}"}

    # 3. Overview analytics for user
    ov = await client.get("/api/v1/analytics/overview", headers=user_headers)
    assert ov.status_code == 200
    assert ov.json()["collected_jobs"] == 0
    assert ov.json()["eligible_matches"] == 0

    # 4. Admin system health & RBAC
    assert (await client.get("/api/v1/admin/system-health", headers=user_headers)).status_code == 403
    health = await client.get("/api/v1/admin/system-health", headers=super_headers)
    assert health.status_code == 200
    assert health.json()["total_users"] == 2

    # 5. Super admin AI usage endpoint & RBAC
    assert (await client.get("/api/v1/superadmin/ai-usage", headers=user_headers)).status_code == 403
    usage = await client.get("/api/v1/superadmin/ai-usage", headers=super_headers)
    assert usage.status_code == 200
    assert len(usage.json()) == 2
    assert all(item["ai_calls_today"] == 0 for item in usage.json())
