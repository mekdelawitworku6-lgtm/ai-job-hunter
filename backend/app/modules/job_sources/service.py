"""Service layer for job sources, YAML seeding, and user source subscriptions."""

import uuid
from pathlib import Path

import yaml
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.job_sources.models import JobSource, UserSource
from app.modules.job_sources.schemas import (
    JobSourceCreate,
    JobSourceUpdate,
    UserSourcePreferenceItem,
    UserSourceRead,
)
from app.modules.users.models import User
from app.modules.users.service import record_audit_log


def normalize_source_identifier(source_type: str, identifier: str) -> str:
    """Normalize @channel / t.me links and URLs consistently."""
    cleaned = identifier.strip()
    if source_type in ("telegram_channel", "telegram_group"):
        if "t.me/" in cleaned:
            slug = cleaned.split("t.me/", maxsplit=1)[1].split("/", maxsplit=1)[0].split("?", maxsplit=1)[0]
            if slug and not slug.startswith("+"):
                cleaned = f"@{slug.lstrip('@')}"
        elif not cleaned.startswith("@") and not cleaned.startswith("+"):
            cleaned = f"@{cleaned}"
        return cleaned.lower()
    return cleaned.rstrip("/")


async def seed_sources_from_yaml(db: AsyncSession, yaml_path: Path) -> int:
    """Load initial job sources from sources.yaml if not already present."""
    if not yaml_path.exists():
        return 0

    data = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
    entries = data.get("sources") or []
    created_count = 0

    for item in entries:
        source_type = str(item.get("type", "")).strip()
        raw_identifier = str(item.get("identifier", "")).strip()
        name = str(item.get("name", raw_identifier)).strip()
        if not source_type or not raw_identifier:
            continue

        identifier = normalize_source_identifier(source_type, raw_identifier)
        existing = await db.execute(
            select(JobSource).where(JobSource.identifier == identifier)
        )
        if existing.scalar_one_or_none() is not None:
            continue

        db.add(
            JobSource(
                name=name,
                source_type=source_type,
                identifier=identifier,
                enabled=bool(item.get("enabled", False)),
                keyword_filters=[str(k).strip() for k in (item.get("keywords") or []) if str(k).strip()],
            )
        )
        created_count += 1

    if created_count:
        await db.commit()
    return created_count


async def list_job_sources(db: AsyncSession) -> list[JobSource]:
    """Return all system-wide job sources."""
    result = await db.execute(select(JobSource).order_by(JobSource.created_at.asc()))
    return list(result.scalars().all())


async def create_job_source(
    db: AsyncSession,
    actor: User,
    payload: JobSourceCreate,
    ip_address: str | None = None,
) -> JobSource:
    """Register a new system-wide job source and record audit entry."""
    identifier = normalize_source_identifier(payload.source_type.value, payload.identifier)
    existing = await db.execute(select(JobSource).where(JobSource.identifier == identifier))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A job source with this identifier already exists.",
        )

    source = JobSource(
        name=payload.name.strip(),
        source_type=payload.source_type.value,
        identifier=identifier,
        enabled=payload.enabled,
        keyword_filters=[k.strip() for k in payload.keyword_filters if k.strip()],
    )
    db.add(source)
    await db.flush()

    await record_audit_log(
        db,
        action="source_changed",
        actor_user_id=actor.id,
        target_type="job_source",
        target_id=str(source.id),
        details={"operation": "created", "identifier": identifier, "type": source.source_type},
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(source)
    return source


async def update_job_source(
    db: AsyncSession,
    actor: User,
    source_id: uuid.UUID,
    payload: JobSourceUpdate,
    ip_address: str | None = None,
) -> JobSource:
    """Pause, resume, or update filters on an existing system-wide job source."""
    source = await db.get(JobSource, source_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job source not found.")

    changes: dict = {}
    if payload.name is not None:
        source.name = payload.name.strip()
        changes["name"] = source.name
    if payload.enabled is not None:
        source.enabled = payload.enabled
        changes["enabled"] = source.enabled
    if payload.keyword_filters is not None:
        source.keyword_filters = [k.strip() for k in payload.keyword_filters if k.strip()]
        changes["keyword_filters"] = source.keyword_filters

    await record_audit_log(
        db,
        action="source_changed",
        actor_user_id=actor.id,
        target_type="job_source",
        target_id=str(source.id),
        details={"operation": "updated", "changes": changes},
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(source)
    return source


async def get_user_sources(db: AsyncSession, user: User) -> list[UserSourceRead]:
    """Return available system sources paired with the user's subscriptions."""
    all_sources = await list_job_sources(db)
    prefs_result = await db.execute(
        select(UserSource).where(UserSource.user_id == user.id)
    )
    prefs_by_source = {row.source_id: row for row in prefs_result.scalars().all()}

    items: list[UserSourceRead] = []
    for src in all_sources:
        pref = prefs_by_source.get(src.id)
        items.append(
            UserSourceRead(
                source_id=src.id,
                name=src.name,
                source_type=src.source_type,
                identifier=src.identifier,
                system_enabled=src.enabled,
                subscribed=pref.enabled if pref is not None else False,
                keyword_filters=list(pref.keyword_filters) if pref is not None else [],
            )
        )
    return items


async def update_user_sources(
    db: AsyncSession,
    user: User,
    items: list[UserSourcePreferenceItem],
) -> list[UserSourceRead]:
    """Upsert per-user source subscriptions and keyword filters."""
    valid_ids_result = await db.execute(select(JobSource.id))
    valid_ids = set(valid_ids_result.scalars().all())

    for item in items:
        if item.source_id not in valid_ids:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Job source {item.source_id} not found.",
            )
        existing_res = await db.execute(
            select(UserSource).where(
                UserSource.user_id == user.id, UserSource.source_id == item.source_id
            )
        )
        pref = existing_res.scalar_one_or_none()
        cleaned_filters = [k.strip() for k in item.keyword_filters if k.strip()]
        if pref is None:
            db.add(
                UserSource(
                    user_id=user.id,
                    source_id=item.source_id,
                    enabled=item.enabled,
                    keyword_filters=cleaned_filters,
                )
            )
        else:
            pref.enabled = item.enabled
            pref.keyword_filters = cleaned_filters

    await db.commit()
    return await get_user_sources(db, user)
