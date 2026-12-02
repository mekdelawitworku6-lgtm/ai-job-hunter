"""Tests for job sources, YAML seeding, website collector, normalization, and deduplication."""

import uuid
from pathlib import Path

import httpx
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.job_collector.manager import poll_website_sources
from app.modules.job_collector.website import WebsiteCollector
from app.modules.job_parser.schemas import RawVacancy
from app.modules.job_parser.service import ingest_raw_vacancies
from app.modules.job_sources.models import JobSource
from app.modules.job_sources.service import seed_sources_from_yaml


async def _bootstrap_and_user(client: AsyncClient) -> tuple[dict[str, str], dict[str, str]]:
    boot = await client.post(
        "/api/v1/auth/bootstrap",
        json={
            "email": "owner@example.com",
            "full_name": "Owner",
            "password": "StrongPassword123!",
        },
    )
    admin_headers = {"Authorization": f"Bearer {boot.json()['access_token']}"}
    inv = await client.post(
        "/api/v1/admin/invitations",
        headers=admin_headers,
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
    return admin_headers, user_headers


async def test_sources_crud_rbac_and_user_subscriptions(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    admin_headers, user_headers = await _bootstrap_and_user(client)

    # 1. Seed from YAML (idempotent)
    seed_file = tmp_path / "sources.yaml"
    seed_file.write_text(
        "sources:\n"
        "  - name: Afriwork\n"
        "    type: telegram_channel\n"
        "    identifier: '@afriwork'\n"
        "    enabled: true\n",
        encoding="utf-8",
    )
    async with session_factory() as db:
        assert await seed_sources_from_yaml(db, seed_file) == 1
        assert await seed_sources_from_yaml(db, seed_file) == 0

    # 2. User cannot create or list admin sources; only admin can
    forbidden = await client.post(
        "/api/v1/sources",
        headers=user_headers,
        json={
            "name": "GeezJobs",
            "source_type": "telegram_channel",
            "identifier": "https://t.me/geezjobs",
        },
    )
    assert forbidden.status_code == 403

    created = await client.post(
        "/api/v1/sources",
        headers=admin_headers,
        json={
            "name": "GeezJobs",
            "source_type": "telegram_channel",
            "identifier": "https://t.me/geezjobs",
            "keyword_filters": ["vacancy", "hiring"],
        },
    )
    assert created.status_code == 201
    source_id = created.json()["id"]
    assert created.json()["identifier"] == "@geezjobs"

    # Admin pauses source
    paused = await client.patch(
        f"/api/v1/sources/{source_id}",
        headers=admin_headers,
        json={"enabled": False},
    )
    assert paused.status_code == 200
    assert paused.json()["enabled"] is False

    # 3. User subscribes to a source with custom keyword filters
    put_me = await client.put(
        "/api/v1/me/sources",
        headers=user_headers,
        json={
            "sources": [
                {"source_id": source_id, "enabled": True, "keyword_filters": ["python", "backend"]}
            ]
        },
    )
    assert put_me.status_code == 200
    matched = next(s for s in put_me.json() if s["source_id"] == source_id)
    assert matched["subscribed"] is True
    assert matched["keyword_filters"] == ["python", "backend"]

    # Audit log contains source_changed
    logs = await client.get("/api/v1/superadmin/audit-logs", headers=admin_headers)
    assert any(entry["action"] == "source_changed" for entry in logs.json())


async def test_collector_normalization_dedup_and_jobs_api(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    admin_headers, user_headers = await _bootstrap_and_user(client)

    # Create two Telegram channels and one website source
    ch1 = await client.post(
        "/api/v1/sources",
        headers=admin_headers,
        json={
            "name": "Afriwork",
            "source_type": "telegram_channel",
            "identifier": "@afriwork",
            "keyword_filters": ["vacancy"],
        },
    )
    ch2 = await client.post(
        "/api/v1/sources",
        headers=admin_headers,
        json={
            "name": "HaHuJobs",
            "source_type": "telegram_channel",
            "identifier": "@hahujobs",
        },
    )
    web = await client.post(
        "/api/v1/sources",
        headers=admin_headers,
        json={
            "name": "Ethiojobs",
            "source_type": "website",
            "identifier": "https://jobs.example.com/listings",
        },
    )
    ch1_id = uuid.UUID(ch1.json()["id"])
    ch2_id = uuid.UUID(ch2.json()["id"])

    # 1. Ingest into ch1: one filtered out (chat noise), one valid vacancy
    async with session_factory() as db:
        src1 = await db.get(JobSource, ch1_id)
        assert src1 is not None
        stats1 = await ingest_raw_vacancies(
            db,
            src1,
            [
                RawVacancy(external_id="100", raw_text="Good morning everyone in the group!"),
                RawVacancy(
                    external_id="101",
                    raw_text=(
                        "Vacancy: Junior Backend Developer\n"
                        "Company: Abyssinia Tech PLC\n"
                        "Location: Addis Ababa\n"
                        "Deadline: 2026-12-20\n"
                        "Requirements: BSc degree, 2 years experience with Python, FastAPI, PostgreSQL.\n"
                        "Apply at https://abyssiniatech.example.com/apply"
                    ),
                ),
            ],
        )
        assert stats1.filtered_out == 1
        assert stats1.inserted == 1
        assert src1.last_message_id == "101"

        # 2. Same vacancy reposted on ch2 (@hahujobs) must deduplicate!
        src2 = await db.get(JobSource, ch2_id)
        assert src2 is not None
        stats2 = await ingest_raw_vacancies(
            db,
            src2,
            [
                RawVacancy(
                    external_id="505",
                    raw_text=(
                        "Job Title: Junior Backend Developer\n"
                        "Company: Abyssinia Tech\n"
                        "Location: Addis Ababa\n"
                        "Closing Date: 2026-12-20\n"
                        "Skills: Python, FastAPI, PostgreSQL"
                    ),
                )
            ],
        )
        assert stats2.duplicates_skipped == 1
        assert stats2.inserted == 0

    # 3. WebsiteCollector with mocked httpx transport
    html = """
    <html><body>
      <article class="job-item">
        <h3><a href="/jobs/42">Data Analyst (Remote)</a></h3>
        <span class="company">Nile Analytics</span>
        <span class="location">Remote</span>
        <p>Requirements: Master degree, 3 years experience in Python, SQL, Pandas. Deadline: 2026-12-28.</p>
      </article>
    </body></html>
    """
    transport = httpx.MockTransport(lambda req: httpx.Response(200, text=html))
    async with httpx.AsyncClient(transport=transport) as mock_http:
        collector = WebsiteCollector(http_client=mock_http)
        inserted = await poll_website_sources(session_factory, collector=collector)
        assert inserted == 1

    # 4. Browse jobs & read full details via API
    jobs_resp = await client.get("/api/v1/jobs", headers=user_headers)
    assert jobs_resp.status_code == 200
    assert len(jobs_resp.json()) == 2  # 1 Telegram + 1 Website (duplicate skipped)

    remote_resp = await client.get("/api/v1/jobs?is_remote=true", headers=user_headers)
    assert remote_resp.status_code == 200
    assert len(remote_resp.json()) == 1
    remote_job_id = remote_resp.json()[0]["id"]

    detail_resp = await client.get(f"/api/v1/jobs/{remote_job_id}", headers=user_headers)
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["company"] == "Nile Analytics"
    assert detail["application_url"] == "https://jobs.example.com/jobs/42"
    assert {"Python", "SQL", "Pandas"} <= set(detail["skills"])
    assert "Nile Analytics" in detail["raw_text"]
    assert web.status_code == 201
