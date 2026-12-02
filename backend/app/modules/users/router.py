"""API routes for authentication, user management, invitations, and administration."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user, require_roles
from app.core.security import UserRole
from app.database.session import get_db
from app.modules.job_parser.models import Job
from app.modules.job_sources.models import JobSource
from app.modules.matching.models import JobMatch
from app.modules.users.models import AuditLog, User
from app.modules.users.schemas import (
    AcceptInviteRequest,
    AdminCreateRequest,
    AuditLogRead,
    BootstrapRequest,
    GlobalSettingsRead,
    GlobalSettingsUpdate,
    InviteCreateRequest,
    InviteRead,
    LoginRequest,
    TokenResponse,
    TwoFASetupResponse,
    TwoFAVerifyRequest,
    UserRead,
    UserStatusUpdate,
)
from app.modules.users.service import (
    accept_invitation,
    authenticate_user,
    bootstrap_super_admin,
    create_admin_user,
    create_invitation,
    delete_user_account_and_data,
    enable_2fa,
    get_global_settings,
    remove_admin_role,
    set_user_active_status,
    setup_2fa,
    update_global_settings,
)

auth_router = APIRouter(prefix="/auth", tags=["auth"])
admin_router = APIRouter(prefix="/admin", tags=["admin"])
superadmin_router = APIRouter(prefix="/superadmin", tags=["superadmin"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@auth_router.get("/bootstrap-status")
async def bootstrap_status(db: AsyncSession = Depends(get_db)) -> dict[str, bool]:
    """Return True only while zero users exist so the UI hides setup afterward."""
    count = int((await db.execute(select(func.count(User.id)))).scalar_one() or 0)
    return {"needs_bootstrap": count == 0}


@auth_router.post("/bootstrap", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def bootstrap(
    payload: BootstrapRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Create the initial super admin account when no users exist."""
    user, token = await bootstrap_super_admin(db, payload, ip_address=_client_ip(request))
    return TokenResponse(access_token=token, user=UserRead.model_validate(user))


@auth_router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Authenticate with email, password, and optional 2FA code."""
    user, token = await authenticate_user(db, payload, ip_address=_client_ip(request))
    return TokenResponse(access_token=token, user=UserRead.model_validate(user))


@auth_router.post("/accept-invite", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def accept_invite(
    payload: AcceptInviteRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Accept an admin invitation, set a password, and activate account."""
    user, token = await accept_invitation(db, payload, ip_address=_client_ip(request))
    return TokenResponse(access_token=token, user=UserRead.model_validate(user))


@auth_router.get("/me", response_model=UserRead)
async def get_me(current_user: User = Depends(get_current_user)) -> UserRead:
    """Return the authenticated user's account profile."""
    return UserRead.model_validate(current_user)


@auth_router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def delete_me(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Delete the current user's account and all stored CV files."""
    await delete_user_account_and_data(db, current_user, ip_address=_client_ip(request))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@auth_router.post("/2fa/setup", response_model=TwoFASetupResponse)
async def two_fa_setup(
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.SUPER_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> TwoFASetupResponse:
    """Generate a TOTP 2FA secret for an admin or super admin."""
    secret, uri = await setup_2fa(db, current_user)
    return TwoFASetupResponse(secret=secret, provisioning_uri=uri)


@auth_router.post("/2fa/enable", response_model=UserRead)
async def two_fa_enable(
    payload: TwoFAVerifyRequest,
    request: Request,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.SUPER_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> UserRead:
    """Verify and activate TOTP 2FA."""
    user = await enable_2fa(db, current_user, payload.code, ip_address=_client_ip(request))
    return UserRead.model_validate(user)


@admin_router.get("/users", response_model=list[UserRead])
async def list_users(
    _: User = Depends(require_roles(UserRole.ADMIN, UserRole.SUPER_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> list[UserRead]:
    """List platform users (admin and super admin; excludes CV contents)."""
    result = await db.execute(select(User).order_by(User.created_at.desc()))
    return [UserRead.model_validate(u) for u in result.scalars().all()]


@admin_router.post("/invitations", response_model=InviteRead, status_code=status.HTTP_201_CREATED)
async def create_invite(
    payload: InviteCreateRequest,
    request: Request,
    actor: User = Depends(require_roles(UserRole.ADMIN, UserRole.SUPER_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> InviteRead:
    """Generate a new invitation code."""
    invite = await create_invitation(db, actor, payload, ip_address=_client_ip(request))
    return InviteRead.model_validate(invite)


@admin_router.patch("/users/{user_id}", response_model=UserRead)
async def update_user_status(
    user_id: uuid.UUID,
    payload: UserStatusUpdate,
    request: Request,
    actor: User = Depends(require_roles(UserRole.ADMIN, UserRole.SUPER_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> UserRead:
    """Enable or disable a user account."""
    user = await set_user_active_status(
        db, actor, user_id, payload.is_active, ip_address=_client_ip(request)
    )
    return UserRead.model_validate(user)


class SystemHealthRead(BaseModel):
    """System health metrics for admins (never exposes CV contents)."""

    total_users: int
    active_sources: int
    paused_sources: int
    sources_with_errors: int
    total_jobs: int


class UserAIUsageRead(BaseModel):
    """Per-user daily AI explanation usage for super admin cost monitoring."""

    user_id: uuid.UUID
    email: str
    full_name: str
    role: str
    ai_calls_today: int
    daily_limit: int


@admin_router.get("/system-health", response_model=SystemHealthRead)
async def admin_system_health(
    _: User = Depends(require_roles(UserRole.ADMIN, UserRole.SUPER_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> SystemHealthRead:
    """Inspect system source health and aggregate counts (no CV content)."""
    total_users = int((await db.execute(select(func.count(User.id)))).scalar_one() or 0)
    active_sources = int(
        (
            await db.execute(select(func.count(JobSource.id)).where(JobSource.enabled.is_(True)))
        ).scalar_one()
        or 0
    )
    paused_sources = int(
        (
            await db.execute(select(func.count(JobSource.id)).where(JobSource.enabled.is_(False)))
        ).scalar_one()
        or 0
    )
    error_sources = int(
        (
            await db.execute(
                select(func.count(JobSource.id)).where(JobSource.last_error.is_not(None))
            )
        ).scalar_one()
        or 0
    )
    total_jobs = int((await db.execute(select(func.count(Job.id)))).scalar_one() or 0)
    return SystemHealthRead(
        total_users=total_users,
        active_sources=active_sources,
        paused_sources=paused_sources,
        sources_with_errors=error_sources,
        total_jobs=total_jobs,
    )


@superadmin_router.get("/ai-usage", response_model=list[UserAIUsageRead])
async def superadmin_ai_usage(
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> list[UserAIUsageRead]:
    """List per-user AI explanation calls made today vs configured daily limit."""
    today_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    global_cfg = await get_global_settings(db)

    users_res = await db.execute(select(User).order_by(User.created_at.asc()))
    counts_res = await db.execute(
        select(JobMatch.user_id, func.count(JobMatch.id))
        .where(JobMatch.ai_explanation.is_not(None), JobMatch.created_at >= today_start)
        .group_by(JobMatch.user_id)
    )
    counts_by_user = {uid: int(cnt) for uid, cnt in counts_res.all()}

    return [
        UserAIUsageRead(
            user_id=u.id,
            email=u.email,
            full_name=u.full_name,
            role=u.role,
            ai_calls_today=counts_by_user.get(u.id, 0),
            daily_limit=(
                u.daily_ai_limit
                if u.daily_ai_limit is not None
                else global_cfg.daily_ai_limit_per_user
            ),
        )
        for u in users_res.scalars().all()
    ]


@superadmin_router.post("/admins", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def add_admin(
    payload: AdminCreateRequest,
    request: Request,
    actor: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> UserRead:
    """Create a new admin user (super admin only)."""
    admin = await create_admin_user(db, actor, payload, ip_address=_client_ip(request))
    return UserRead.model_validate(admin)


@superadmin_router.delete("/admins/{user_id}", response_model=UserRead)
async def delete_admin(
    user_id: uuid.UUID,
    request: Request,
    actor: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> UserRead:
    """Demote an admin to a regular user (super admin only)."""
    user = await remove_admin_role(db, actor, user_id, ip_address=_client_ip(request))
    return UserRead.model_validate(user)


@superadmin_router.get("/settings", response_model=GlobalSettingsRead)
async def read_global_settings(
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> GlobalSettingsRead:
    """Fetch global settings and AI usage limits."""
    return await get_global_settings(db)


@superadmin_router.put("/settings", response_model=GlobalSettingsRead)
async def write_global_settings(
    payload: GlobalSettingsUpdate,
    request: Request,
    actor: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> GlobalSettingsRead:
    """Update global settings and AI usage limits."""
    return await update_global_settings(db, actor, payload, ip_address=_client_ip(request))


@superadmin_router.get("/audit-logs", response_model=list[AuditLogRead])
async def list_audit_logs(
    limit: int = 100,
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> list[AuditLogRead]:
    """View security and administrative audit logs."""
    capped = max(1, min(limit, 500))
    result = await db.execute(
        select(AuditLog).order_by(AuditLog.created_at.desc()).limit(capped)
    )
    return [AuditLogRead.model_validate(item) for item in result.scalars().all()]
