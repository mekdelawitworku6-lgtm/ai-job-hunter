"""Tests for 3-stage matching engine, AI cost control, saved jobs, applications, and Telegram bot."""

import uuid
from datetime import UTC, datetime, timedelta

from aiogram.types import InlineKeyboardMarkup
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.job_parser.schemas import RawVacancy
from app.modules.job_parser.service import ingest_raw_vacancies
from app.modules.job_sources.models import JobSource
from app.modules.matching.ai_explainer import AIExplanationResult
from app.modules.matching.service import run_matching_for_jobs
from app.modules.notifications.service import (
    dispatch_pending_notifications,
    handle_addsource_command,
    handle_latest_command,
    handle_save_callback,
    handle_saved_command,
    handle_sources_command,
    handle_threshold_command,
    handle_toggle_source_command,
    link_telegram_account,
)


class _FakeExplainer:
    def __init__(self) -> None:
        self.calls: int = 0

    async def explain(
        self,
        *,
        profile_summary: str,
        profile_skills: list[str],
        job_title: str,
        company: str,
        job_text: str,
        score: float,
        missing_skills: list[str],
    ) -> AIExplanationResult:
        self.calls += 1
        return AIExplanationResult(
            explanation=f"Strong fit for {job_title} ({score}/100).",
            recommendation="apply",
        )


async def _setup_users_and_profiles(
    client: AsyncClient,
) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    boot = await client.post(
        "/api/v1/auth/bootstrap",
        json={
            "email": "owner@example.com",
            "full_name": "Owner",
            "password": "StrongPassword123!",
        },
    )
    admin_headers = {"Authorization": f"Bearer {boot.json()['access_token']}"}

    async def _invite_and_accept(email: str) -> dict[str, str]:
        inv = await client.post(
            "/api/v1/admin/invitations",
            headers=admin_headers,
            json={"email": email, "role": "user"},
        )
        acc = await client.post(
            "/api/v1/auth/accept-invite",
            json={
                "code": inv.json()["code"],
                "email": email,
                "full_name": email.split("@")[0],
                "password": "UserPassword123!",
            },
        )
        return {"Authorization": f"Bearer {acc.json()['access_token']}"}

    alice = await _invite_and_accept("alice@example.com")
    bob = await _invite_and_accept("bob@example.com")

    # Alice has a Backend Developer profile (2 yrs exp, bachelor, Addis Ababa / Remote)
    p1 = await client.post(
        "/api/v1/cv/profiles",
        headers=alice,
        json={
            "profile_name": "Backend Developer",
            "target_role": "Backend Python Developer",
            "education_level": "bachelor",
            "experience_years": 2,
            "preferred_locations": ["Addis Ababa", "Remote"],
            "score_threshold": 70,
            "skills": ["Python", "FastAPI", "PostgreSQL"],
        },
    )
    assert p1.status_code == 201

    # Bob has a separate Accounting profile
    p2 = await client.post(
        "/api/v1/cv/profiles",
        headers=bob,
        json={
            "profile_name": "Accountant",
            "target_role": "Senior Accountant",
            "education_level": "master",
            "experience_years": 5,
            "preferred_locations": ["Addis Ababa"],
            "score_threshold": 70,
            "skills": ["IFRS", "QuickBooks", "Excel"],
        },
    )
    assert p2.status_code == 201
    return admin_headers, alice, bob


async def test_three_stage_matching_and_ai_quota(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    admin_headers, alice, _bob = await _setup_users_and_profiles(client)

    # Set global daily AI limit = 1 to verify cost control
    await client.put(
        "/api/v1/superadmin/settings",
        headers=admin_headers,
        json={"daily_ai_limit_per_user": 1},
    )

    src_resp = await client.post(
        "/api/v1/sources",
        headers=admin_headers,
        json={"name": "Afriwork", "source_type": "telegram_channel", "identifier": "@afriwork"},
    )
    src_id = uuid.UUID(src_resp.json()["id"])

    future = (datetime.now(UTC) + timedelta(days=10)).date().isoformat()
    past = (datetime.now(UTC) - timedelta(days=2)).date().isoformat()

    async with session_factory() as db:
        src = await db.get(JobSource, src_id)
        assert src is not None
        stats = await ingest_raw_vacancies(
            db,
            src,
            [
                # 1. Strong eligible match #1 (should trigger AI)
                RawVacancy(
                    external_id="1",
                    raw_text=(
                        "Job Title: Backend Python Developer\n"
                        "Company: Abyssinia Cloud\n"
                        "Location: Addis Ababa\n"
                        f"Deadline: {future}\n"
                        "BSc degree, 1 year experience with Python, FastAPI, PostgreSQL.\n"
                        "https://apply.example.com/1"
                    ),
                ),
                # 2. Strong eligible match #2 (hits daily_ai_limit=1, so AI skipped!)
                RawVacancy(
                    external_id="2",
                    raw_text=(
                        "Job Title: Junior Python Developer\n"
                        "Company: Nile Tech\n"
                        "Location: Remote\n"
                        f"Deadline: {future}\n"
                        "BSc degree, 1 year experience with Python, FastAPI.\n"
                        "https://apply.example.com/2"
                    ),
                ),
                # 3. Ineligible: expired deadline
                RawVacancy(
                    external_id="3",
                    raw_text=(
                        "Job Title: Python Backend Engineer\n"
                        "Company: Old Corp\n"
                        "Location: Addis Ababa\n"
                        f"Deadline: {past}\n"
                        "Python, FastAPI, PostgreSQL"
                    ),
                ),
                # 4. Ineligible: wrong city + too much experience + PhD required
                RawVacancy(
                    external_id="4",
                    raw_text=(
                        "Job Title: Principal Python Architect\n"
                        "Company: Hawassa Systems\n"
                        "Location: Hawassa\n"
                        f"Deadline: {future}\n"
                        "PhD required, 8 years experience in Python, FastAPI"
                    ),
                ),
            ],
        )
        assert stats.inserted == 4

        explainer = _FakeExplainer()
        await run_matching_for_jobs(db, stats.inserted_job_ids, ai_explainer=explainer)
        # AI called only ONCE (daily limit = 1, and ineligible jobs never call AI)
        assert explainer.calls == 1

    # Query Alice's eligible matches
    eligible_resp = await client.get("/api/v1/matches?eligible_only=true", headers=alice)
    assert eligible_resp.status_code == 200
    eligible = eligible_resp.json()
    assert len(eligible) == 2
    assert all(m["score"] >= 70 for m in eligible)
    # Exactly one got AI explanation due to daily limit = 1
    ai_populated = [m for m in eligible if m["ai_explanation"] is not None]
    assert len(ai_populated) == 1

    # Query all matches including ineligible to inspect reasons
    all_resp = await client.get("/api/v1/matches?eligible_only=false", headers=alice)
    assert all_resp.status_code == 200
    ineligible = [m for m in all_resp.json() if not m["eligible"]]
    assert len(ineligible) == 2
    assert all(m["score"] == 0.0 for m in ineligible)
    reasons_text = " ".join(" ".join(m["ineligible_reasons"]) for m in ineligible)
    assert "Deadline has passed" in reasons_text
    assert "Location" in reasons_text


async def test_saved_jobs_applications_and_telegram_bot_flow(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    admin_headers, alice, bob = await _setup_users_and_profiles(client)

    src_resp = await client.post(
        "/api/v1/sources",
        headers=admin_headers,
        json={"name": "GeezJobs", "source_type": "telegram_channel", "identifier": "@geezjobs"},
    )
    src_id = uuid.UUID(src_resp.json()["id"])
    future = (datetime.now(UTC) + timedelta(days=7)).date().isoformat()

    async with session_factory() as db:
        src = await db.get(JobSource, src_id)
        assert src is not None
        stats = await ingest_raw_vacancies(
            db,
            src,
            [
                RawVacancy(
                    external_id="10",
                    raw_text=(
                        "Job Title: Backend Python Developer\n"
                        "Company: Sheba FinTech\n"
                        "Location: Addis Ababa\n"
                        f"Deadline: {future}\n"
                        "Skills: Python, FastAPI, PostgreSQL\n"
                        "https://shebafintech.example.com/apply"
                    ),
                )
            ],
        )
        job_id = stats.inserted_job_ids[0]
        await run_matching_for_jobs(db, stats.inserted_job_ids, ai_explainer=_FakeExplainer())

    # 1. Alice links Telegram via one-time link code
    link_resp = await client.post("/api/v1/telegram/link-code", headers=alice)
    assert link_resp.status_code == 201
    code = link_resp.json()["code"]

    # Admin also links Telegram to test admin bot commands
    admin_link = await client.post("/api/v1/telegram/link-code", headers=admin_headers)
    admin_code = admin_link.json()["code"]

    sent_alerts: list[tuple[str, str, InlineKeyboardMarkup]] = []

    async def _fake_sender(chat_id: str, text: str, markup: InlineKeyboardMarkup) -> str:
        sent_alerts.append((chat_id, text, markup))
        return "tg-msg-99"

    async with session_factory() as db:
        reply_alice = await link_telegram_account(db, "111222", code)
        assert "Linked successfully" in reply_alice
        reply_admin = await link_telegram_account(db, "999888", admin_code)
        assert "Linked successfully" in reply_admin

        # Dispatch pending Telegram alerts
        count = await dispatch_pending_notifications(db, sender=_fake_sender)
        assert count == 1
        assert len(sent_alerts) == 1
        assert "Backend Python Developer" in sent_alerts[0][1]
        assert "Sheba FinTech" in sent_alerts[0][1]

        # Re-running dispatch does not duplicate notifications
        assert await dispatch_pending_notifications(db, sender=_fake_sender) == 0

        # Non-admin Alice cannot run /addsource; admin can
        assert "Only admins" in await handle_addsource_command(db, "111222", "@hahujobs")
        assert "Added source" in await handle_addsource_command(db, "999888", "@hahujobs")
        assert "paused" in await handle_toggle_source_command(db, "999888", "@hahujobs", enabled=False)
        assert "Sources:" in await handle_sources_command(db, "111222")

        # Alice bot commands & inline save button
        assert "Backend Python Developer" in await handle_latest_command(db, "111222")
        assert "75/100" in await handle_threshold_command(db, "111222", "75")
        assert "saved" in (await handle_save_callback(db, "111222", str(job_id))).lower()
        assert "Backend Python Developer" in await handle_saved_command(db, "111222")

    # 2. Alice's notifications, saved jobs, and applications endpoints
    notifs = await client.get("/api/v1/notifications", headers=alice)
    assert notifs.status_code == 200
    assert len(notifs.json()) == 1
    assert notifs.json()[0]["delivered"] is True

    saved = await client.get("/api/v1/saved-jobs", headers=alice)
    assert saved.status_code == 200
    assert len(saved.json()) == 1

    app_create = await client.post(
        "/api/v1/applications",
        headers=alice,
        json={"job_id": str(job_id), "status": "applied", "notes": "Sent CV via portal"},
    )
    assert app_create.status_code == 201
    app_id = app_create.json()["id"]

    app_patch = await client.patch(
        f"/api/v1/applications/{app_id}",
        headers=alice,
        json={"status": "interview", "notes": "Scheduled technical interview"},
    )
    assert app_patch.status_code == 200
    assert app_patch.json()["status"] == "interview"
    assert len(app_patch.json()["history"]) == 2

    # 3. Cross-user isolation: Bob cannot see Alice's saved jobs, applications, or notifications
    assert (await client.get("/api/v1/saved-jobs", headers=bob)).json() == []
    assert (await client.get("/api/v1/applications", headers=bob)).json() == []
    assert (await client.get("/api/v1/notifications", headers=bob)).json() == []
    bob_patch = await client.patch(
        f"/api/v1/applications/{app_id}",
        headers=bob,
        json={"status": "rejected"},
    )
    assert bob_patch.status_code == 404
