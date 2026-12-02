"""API routes for CV upload, private document management, editable profiles, and settings."""

import uuid
from pathlib import Path

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.database.session import get_db
from app.modules.cv_parser.models import CVDocument
from app.modules.cv_parser.schemas import (
    CVDocumentRead,
    CVProfileCreate,
    CVProfileRead,
    CVProfileUpdate,
    CVUploadResponse,
    UserSettingsRead,
    UserSettingsUpdate,
)
from app.modules.cv_parser.service import (
    create_user_profile,
    delete_owned_cv_document,
    get_owned_cv_document,
    get_primary_profile,
    list_user_profiles,
    to_profile_read,
    update_user_profile,
    upload_and_parse_cv,
)
from app.modules.users.models import User

cv_router = APIRouter(prefix="/cv", tags=["cv"])
settings_router = APIRouter(prefix="/settings", tags=["settings"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@cv_router.post("/upload", response_model=CVUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_cv(
    request: Request,
    file: UploadFile = File(...),
    profile_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CVUploadResponse:
    """Upload a PDF or DOCX CV, extract text/skills, and update or create a profile."""
    data = await file.read()
    document, profile = await upload_and_parse_cv(
        db,
        current_user,
        filename=file.filename or "cv.pdf",
        content_type=file.content_type or "application/octet-stream",
        data=data,
        profile_id=profile_id,
        ip_address=_client_ip(request),
    )
    return CVUploadResponse(
        document=CVDocumentRead.model_validate(document),
        profile=to_profile_read(profile),
        extracted_text_preview=document.extracted_text[:400],
    )


@cv_router.get("/documents", response_model=list[CVDocumentRead])
async def list_cv_documents(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[CVDocumentRead]:
    """List uploaded CV documents belonging strictly to the current user."""
    result = await db.execute(
        select(CVDocument)
        .where(CVDocument.user_id == current_user.id)
        .order_by(CVDocument.version.desc())
    )
    return [CVDocumentRead.model_validate(doc) for doc in result.scalars().all()]


@cv_router.get("/documents/{doc_id}/download")
async def download_cv_document(
    doc_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FileResponse:
    """Download an uploaded CV file belonging strictly to the current user."""
    doc = await get_owned_cv_document(db, current_user, doc_id)
    path = Path(doc.storage_path)
    if not path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CV file missing on disk.")
    return FileResponse(
        path=path,
        filename=doc.original_filename,
        media_type=doc.content_type,
    )


@cv_router.delete("/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_cv_document(
    doc_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Delete an uploaded CV file belonging strictly to the current user."""
    await delete_owned_cv_document(db, current_user, doc_id, ip_address=_client_ip(request))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@cv_router.get("/profile", response_model=CVProfileRead)
async def get_profile(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CVProfileRead:
    """View the user's primary extracted job profile."""
    profile = await get_primary_profile(db, current_user)
    return to_profile_read(profile)


@cv_router.put("/profile", response_model=CVProfileRead)
async def update_profile(
    payload: CVProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CVProfileRead:
    """Edit the user's primary job profile."""
    profile = await update_user_profile(db, current_user, payload)
    return to_profile_read(profile)


@cv_router.get("/profiles", response_model=list[CVProfileRead])
async def list_profiles(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[CVProfileRead]:
    """List all job profiles belonging to the current user."""
    profiles = await list_user_profiles(db, current_user)
    return [to_profile_read(p) for p in profiles]


@cv_router.post("/profiles", response_model=CVProfileRead, status_code=status.HTTP_201_CREATED)
async def create_profile(
    payload: CVProfileCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CVProfileRead:
    """Create an additional job profile (e.g. Developer vs Accounting)."""
    profile = await create_user_profile(db, current_user, payload)
    return to_profile_read(profile)


@cv_router.put("/profiles/{profile_id}", response_model=CVProfileRead)
async def update_specific_profile(
    profile_id: uuid.UUID,
    payload: CVProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CVProfileRead:
    """Edit a specific job profile owned by the current user."""
    profile = await update_user_profile(db, current_user, payload, profile_id=profile_id)
    return to_profile_read(profile)


@settings_router.get("", response_model=UserSettingsRead)
async def get_settings_view(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserSettingsRead:
    """View preferences, score weights, and alert threshold for the active profile."""
    profile = await get_primary_profile(db, current_user)
    return UserSettingsRead(
        profile_id=profile.id,
        preferred_locations=list(profile.preferred_locations),
        score_threshold=profile.score_threshold,
        score_weights=dict(profile.score_weights),
    )


@settings_router.put("", response_model=UserSettingsRead)
async def update_settings_view(
    payload: UserSettingsUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserSettingsRead:
    """Update preferences, weights, and threshold for the active profile."""
    profile = await update_user_profile(
        db,
        current_user,
        CVProfileUpdate(
            preferred_locations=payload.preferred_locations,
            score_threshold=payload.score_threshold,
            score_weights=payload.score_weights,
        ),
    )
    return UserSettingsRead(
        profile_id=profile.id,
        preferred_locations=list(profile.preferred_locations),
        score_threshold=profile.score_threshold,
        score_weights=dict(profile.score_weights),
    )
