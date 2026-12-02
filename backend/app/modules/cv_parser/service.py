"""Service layer for CV upload, private file storage, text extraction, and profiles."""

import uuid
from pathlib import Path

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.modules.cv_parser.extractor import (
    extract_profile_fields,
    extract_text_from_docx,
    extract_text_from_pdf,
)
from app.modules.cv_parser.models import (
    DEFAULT_SCORE_WEIGHTS,
    CVDocument,
    CVProfile,
    ProfileSkill,
    Skill,
)
from app.modules.cv_parser.schemas import CVProfileCreate, CVProfileRead, CVProfileUpdate
from app.modules.users.models import User
from app.modules.users.service import record_audit_log

MAX_CV_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB


async def _upsert_skills(
    db: AsyncSession, skill_items: list[tuple[str, str, str]]
) -> list[Skill]:
    """Ensure normalized skill rows exist and return them."""
    skills: list[Skill] = []
    seen: set[str] = set()
    for norm_name, display_name, category in skill_items:
        norm = norm_name.strip().lower()
        if not norm or norm in seen:
            continue
        seen.add(norm)
        result = await db.execute(select(Skill).where(Skill.name == norm))
        skill = result.scalar_one_or_none()
        if skill is None:
            skill = Skill(name=norm, display_name=display_name.strip() or norm, category=category)
            db.add(skill)
            await db.flush()
        skills.append(skill)
    return skills


async def _replace_profile_skills(
    db: AsyncSession, profile: CVProfile, skill_names: list[str]
) -> None:
    """Replace all skills associated with a profile from a list of display names."""
    existing_links = await db.execute(
        select(ProfileSkill).where(ProfileSkill.profile_id == profile.id)
    )
    for link in existing_links.scalars().all():
        await db.delete(link)
    await db.flush()

    items = [(name.strip().lower(), name.strip(), "general") for name in skill_names if name.strip()]
    skills = await _upsert_skills(db, items)
    for skill in skills:
        db.add(ProfileSkill(profile_id=profile.id, skill_id=skill.id))
    await db.flush()


async def _load_profile_with_skills(db: AsyncSession, profile_id: uuid.UUID) -> CVProfile:
    result = await db.execute(
        select(CVProfile)
        .options(selectinload(CVProfile.profile_skills).selectinload(ProfileSkill.skill))
        .execution_options(populate_existing=True)
        .where(CVProfile.id == profile_id)
    )
    return result.scalar_one()


def to_profile_read(profile: CVProfile) -> CVProfileRead:
    """Convert an ORM CVProfile (with loaded skills) into CVProfileRead."""
    skill_names = sorted({ps.skill.display_name for ps in profile.profile_skills if ps.skill})
    return CVProfileRead(
        id=profile.id,
        cv_document_id=profile.cv_document_id,
        profile_name=profile.profile_name,
        target_role=profile.target_role,
        summary=profile.summary,
        education_level=profile.education_level,
        experience_years=profile.experience_years,
        preferred_locations=list(profile.preferred_locations),
        score_threshold=profile.score_threshold,
        score_weights=dict(profile.score_weights),
        skills=skill_names,
        is_active=profile.is_active,
        created_at=profile.created_at,
        updated_at=profile.updated_at,
    )


async def upload_and_parse_cv(
    db: AsyncSession,
    user: User,
    *,
    filename: str,
    content_type: str,
    data: bytes,
    profile_id: uuid.UUID | None = None,
    ip_address: str | None = None,
) -> tuple[CVDocument, CVProfile]:
    """Validate, store privately, extract text/skills, and link to a CVProfile."""
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty file uploaded.")
    if len(data) > MAX_CV_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_ENTITY_TOO_LARGE,
            detail="CV file exceeds the 10 MB limit.",
        )

    ext = Path(filename or "").suffix.lower()
    if ext == ".pdf":
        try:
            raw_text = extract_text_from_pdf(data)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unable to parse PDF file.",
            ) from exc
    elif ext == ".docx":
        try:
            raw_text = extract_text_from_docx(data)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unable to parse DOCX file.",
            ) from exc
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported CV format. Please upload a .pdf or .docx file.",
        )

    user_dir = Path(settings.cv_storage_dir).resolve() / str(user.id)
    user_dir.mkdir(parents=True, exist_ok=True)
    stored_path = user_dir / f"{uuid.uuid4()}{ext}"
    stored_path.write_bytes(data)

    ver_result = await db.execute(
        select(func.max(CVDocument.version)).where(CVDocument.user_id == user.id)
    )
    next_version = (ver_result.scalar_one() or 0) + 1

    document = CVDocument(
        user_id=user.id,
        original_filename=Path(filename).name,
        storage_path=str(stored_path),
        content_type=content_type or "application/octet-stream",
        file_size_bytes=len(data),
        extracted_text=raw_text,
        version=next_version,
    )
    db.add(document)
    await db.flush()

    extracted = extract_profile_fields(raw_text)
    profile: CVProfile | None = None
    if profile_id is not None:
        res = await db.execute(
            select(CVProfile).where(CVProfile.id == profile_id, CVProfile.user_id == user.id)
        )
        profile = res.scalar_one_or_none()
        if profile is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")
    else:
        res = await db.execute(
            select(CVProfile)
            .where(CVProfile.user_id == user.id)
            .order_by(CVProfile.created_at.asc())
            .limit(1)
        )
        profile = res.scalar_one_or_none()

    if profile is None:
        profile = CVProfile(
            user_id=user.id,
            cv_document_id=document.id,
            profile_name="Primary Profile",
            summary=extracted.summary,
            education_level=extracted.education_level,
            experience_years=extracted.experience_years,
            preferred_locations=["Addis Ababa", "Remote"],
            score_threshold=70,
            score_weights=dict(DEFAULT_SCORE_WEIGHTS),
        )
        db.add(profile)
        await db.flush()
    else:
        profile.cv_document_id = document.id
        if extracted.summary:
            profile.summary = extracted.summary
        profile.education_level = extracted.education_level
        profile.experience_years = extracted.experience_years

    skills = await _upsert_skills(db, extracted.skills)
    existing_links = await db.execute(
        select(ProfileSkill.skill_id).where(ProfileSkill.profile_id == profile.id)
    )
    existing_skill_ids = set(existing_links.scalars().all())
    for skill in skills:
        if skill.id not in existing_skill_ids:
            db.add(ProfileSkill(profile_id=profile.id, skill_id=skill.id))

    await record_audit_log(
        db,
        action="cv_uploaded",
        actor_user_id=user.id,
        target_type="cv_document",
        target_id=str(document.id),
        details={"version": next_version, "filename": document.original_filename},
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(document)
    loaded_profile = await _load_profile_with_skills(db, profile.id)
    return document, loaded_profile


async def list_user_profiles(db: AsyncSession, user: User) -> list[CVProfile]:
    """Return all CV profiles owned by the user."""
    result = await db.execute(
        select(CVProfile)
        .options(selectinload(CVProfile.profile_skills).selectinload(ProfileSkill.skill))
        .where(CVProfile.user_id == user.id)
        .order_by(CVProfile.created_at.asc())
    )
    return list(result.scalars().all())


async def get_primary_profile(db: AsyncSession, user: User) -> CVProfile:
    """Return the user's primary (first active) profile or raise 404."""
    result = await db.execute(
        select(CVProfile)
        .options(selectinload(CVProfile.profile_skills).selectinload(ProfileSkill.skill))
        .where(CVProfile.user_id == user.id)
        .order_by(CVProfile.is_active.desc(), CVProfile.created_at.asc())
        .limit(1)
    )
    profile = result.scalar_one_or_none()
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No CV profile found. Upload a CV or create a profile first.",
        )
    return profile


async def create_user_profile(
    db: AsyncSession, user: User, payload: CVProfileCreate
) -> CVProfile:
    """Create a new editable job profile for the user."""
    profile = CVProfile(
        user_id=user.id,
        profile_name=payload.profile_name.strip(),
        target_role=payload.target_role.strip(),
        summary=payload.summary.strip(),
        education_level=payload.education_level.strip().lower(),
        experience_years=payload.experience_years,
        preferred_locations=payload.preferred_locations,
        score_threshold=payload.score_threshold,
        score_weights=payload.score_weights,
    )
    db.add(profile)
    await db.flush()
    if payload.skills:
        await _replace_profile_skills(db, profile, payload.skills)
    await db.commit()
    return await _load_profile_with_skills(db, profile.id)


async def update_user_profile(
    db: AsyncSession,
    user: User,
    payload: CVProfileUpdate,
    profile_id: uuid.UUID | None = None,
) -> CVProfile:
    """Update a profile strictly owned by the user."""
    if profile_id is None:
        profile = await get_primary_profile(db, user)
    else:
        res = await db.execute(
            select(CVProfile).where(CVProfile.id == profile_id, CVProfile.user_id == user.id)
        )
        profile = res.scalar_one_or_none()
        if profile is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")

    if payload.profile_name is not None:
        profile.profile_name = payload.profile_name.strip()
    if payload.target_role is not None:
        profile.target_role = payload.target_role.strip()
    if payload.summary is not None:
        profile.summary = payload.summary.strip()
    if payload.education_level is not None:
        profile.education_level = payload.education_level.strip().lower()
    if payload.experience_years is not None:
        profile.experience_years = payload.experience_years
    if payload.preferred_locations is not None:
        profile.preferred_locations = payload.preferred_locations
    if payload.score_threshold is not None:
        profile.score_threshold = payload.score_threshold
    if payload.score_weights is not None:
        profile.score_weights = payload.score_weights
    if payload.is_active is not None:
        profile.is_active = payload.is_active
    if payload.skills is not None:
        await _replace_profile_skills(db, profile, payload.skills)

    await db.commit()
    return await _load_profile_with_skills(db, profile.id)


async def get_owned_cv_document(
    db: AsyncSession, user: User, doc_id: uuid.UUID
) -> CVDocument:
    """Fetch a CVDocument strictly owned by the calling user."""
    result = await db.execute(
        select(CVDocument).where(CVDocument.id == doc_id, CVDocument.user_id == user.id)
    )
    doc = result.scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CV document not found.")
    return doc


async def delete_owned_cv_document(
    db: AsyncSession, user: User, doc_id: uuid.UUID, ip_address: str | None = None
) -> None:
    """Delete a CVDocument from private storage and database."""
    doc = await get_owned_cv_document(db, user, doc_id)
    path = Path(doc.storage_path)
    if path.exists():
        path.unlink(missing_ok=True)
    await record_audit_log(
        db,
        action="cv_deleted",
        actor_user_id=user.id,
        target_type="cv_document",
        target_id=str(doc.id),
        ip_address=ip_address,
    )
    await db.delete(doc)
    await db.commit()
