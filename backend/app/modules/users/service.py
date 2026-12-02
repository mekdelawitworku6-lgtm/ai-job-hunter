"""Service layer for user management, authentication, invitations, and audit logs."""

import secrets
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import (
    UserRole,
    create_access_token,
    generate_totp_secret,
    get_totp_provisioning_uri,
    hash_password,
    login_rate_limiter,
    verify_password,
    verify_totp_code,
)
from app.modules.cv_parser.models import CVDocument
from app.modules.users.models import AuditLog, Invitation, PlatformSetting, User
from app.modules.users.schemas import (
    AcceptInviteRequest,
    AdminCreateRequest,
    BootstrapRequest,
    GlobalSettingsRead,
    GlobalSettingsUpdate,
    InviteCreateRequest,
    LoginRequest,
)


async def record_audit_log(
    db: AsyncSession,
    *,
    action: str,
    actor_user_id: uuid.UUID | None = None,
    target_type: str | None = None,
    target_id: str | None = None,
    details: dict | None = None,
    ip_address: str | None = None,
) -> AuditLog:
    """Append an immutable entry to the audit log."""
    entry = AuditLog(
        actor_user_id=actor_user_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        details=details or {},
        ip_address=ip_address,
    )
    db.add(entry)
    await db.flush()
    return entry


def _normalize_email(email: str) -> str:
    return email.strip().lower()


async def bootstrap_super_admin(
    db: AsyncSession, payload: BootstrapRequest, ip_address: str | None = None
) -> tuple[User, str]:
    """Create the very first super_admin account when the database is empty."""
    count_result = await db.execute(select(func.count(User.id)))
    if (count_result.scalar_one() or 0) > 0:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bootstrap is disabled once an account already exists.",
        )

    user = User(
        email=_normalize_email(payload.email),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=UserRole.SUPER_ADMIN.value,
        is_active=True,
    )
    db.add(user)
    await db.flush()
    await record_audit_log(
        db,
        action="superadmin_bootstrapped",
        actor_user_id=user.id,
        target_type="user",
        target_id=str(user.id),
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(user)
    token = create_access_token(str(user.id), user.role)
    return user, token


async def authenticate_user(
    db: AsyncSession, payload: LoginRequest, ip_address: str | None = None
) -> tuple[User, str]:
    """Authenticate email + password (+ 2FA if enabled) with rate limiting."""
    email = _normalize_email(payload.email)
    rate_key = f"{ip_address or 'local'}:{email}"

    if login_rate_limiter.is_blocked(rate_key):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Please wait and try again.",
        )

    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()

    if user is None or not verify_password(payload.password, user.password_hash):
        login_rate_limiter.record_failure(rate_key)
        await record_audit_log(
            db,
            action="login_failed",
            actor_user_id=user.id if user else None,
            details={"email": email},
            ip_address=ip_address,
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled.",
        )

    if user.totp_enabled:
        if not payload.totp_code or not user.totp_secret:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Two-factor authentication code required.",
            )
        if not verify_totp_code(user.totp_secret, payload.totp_code):
            login_rate_limiter.record_failure(rate_key)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid two-factor authentication code.",
            )

    login_rate_limiter.reset(rate_key)
    await record_audit_log(
        db,
        action="login",
        actor_user_id=user.id,
        target_type="user",
        target_id=str(user.id),
        ip_address=ip_address,
    )
    await db.commit()
    token = create_access_token(str(user.id), user.role)
    return user, token


async def create_invitation(
    db: AsyncSession,
    actor: User,
    payload: InviteCreateRequest,
    ip_address: str | None = None,
) -> Invitation:
    """Create an invite code; only super_admin may invite admins."""
    if payload.role != UserRole.USER and actor.role != UserRole.SUPER_ADMIN.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only super admin can create elevated role invitations.",
        )

    invite = Invitation(
        code=secrets.token_urlsafe(18),
        email=_normalize_email(payload.email) if payload.email else None,
        role=payload.role.value,
        created_by_id=actor.id,
        expires_at=datetime.now(UTC) + timedelta(hours=payload.expires_in_hours),
    )
    db.add(invite)
    await db.flush()
    await record_audit_log(
        db,
        action="invite_created",
        actor_user_id=actor.id,
        target_type="invitation",
        target_id=str(invite.id),
        details={"role": invite.role, "email": invite.email},
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(invite)
    return invite


async def accept_invitation(
    db: AsyncSession, payload: AcceptInviteRequest, ip_address: str | None = None
) -> tuple[User, str]:
    """Activate a new user account from an unexpired, unused invitation code."""
    result = await db.execute(select(Invitation).where(Invitation.code == payload.code.strip()))
    invite = result.scalar_one_or_none()
    if invite is None or invite.used_at is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or already used invitation code.",
        )

    expires_at = invite.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at < datetime.now(UTC):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invitation code has expired.",
        )

    email = _normalize_email(payload.email)
    if invite.email and invite.email != email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invitation email does not match.",
        )

    existing = await db.execute(select(User).where(User.email == email))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=invite.role,
        is_active=True,
    )
    db.add(user)
    await db.flush()

    invite.used_by_id = user.id
    invite.used_at = datetime.now(UTC)

    await record_audit_log(
        db,
        action="invite_accepted",
        actor_user_id=user.id,
        target_type="user",
        target_id=str(user.id),
        details={"invitation_id": str(invite.id), "role": user.role},
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(user)
    token = create_access_token(str(user.id), user.role)
    return user, token


async def setup_2fa(db: AsyncSession, user: User) -> tuple[str, str]:
    """Generate and store a pending TOTP secret for the user."""
    secret = generate_totp_secret()
    user.totp_secret = secret
    user.totp_enabled = False
    await db.commit()
    return secret, get_totp_provisioning_uri(secret, user.email)


async def enable_2fa(
    db: AsyncSession, user: User, code: str, ip_address: str | None = None
) -> User:
    """Verify a TOTP code and enable 2FA on the user account."""
    if not user.totp_secret or not verify_totp_code(user.totp_secret, code):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid 2FA verification code.",
        )
    user.totp_enabled = True
    await record_audit_log(
        db,
        action="2fa_enabled",
        actor_user_id=user.id,
        target_type="user",
        target_id=str(user.id),
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(user)
    return user


async def set_user_active_status(
    db: AsyncSession,
    actor: User,
    target_user_id: uuid.UUID,
    is_active: bool,
    ip_address: str | None = None,
) -> User:
    """Enable or disable a user account."""
    result = await db.execute(select(User).where(User.id == target_user_id))
    target = result.scalar_one_or_none()
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    if target.role == UserRole.SUPER_ADMIN.value and not is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Super admin account cannot be disabled.",
        )

    target.is_active = is_active
    await record_audit_log(
        db,
        action="user_status_changed",
        actor_user_id=actor.id,
        target_type="user",
        target_id=str(target.id),
        details={"is_active": is_active},
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(target)
    return target


async def create_admin_user(
    db: AsyncSession,
    actor: User,
    payload: AdminCreateRequest,
    ip_address: str | None = None,
) -> User:
    """Create an admin account (super admin only)."""
    email = _normalize_email(payload.email)
    existing = await db.execute(select(User).where(User.email == email))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User with this email already exists.",
        )

    admin = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=UserRole.ADMIN.value,
        is_active=True,
    )
    db.add(admin)
    await db.flush()
    await record_audit_log(
        db,
        action="admin_created",
        actor_user_id=actor.id,
        target_type="user",
        target_id=str(admin.id),
        details={"email": email},
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(admin)
    return admin


async def remove_admin_role(
    db: AsyncSession,
    actor: User,
    target_user_id: uuid.UUID,
    ip_address: str | None = None,
) -> User:
    """Demote an admin back to standard user role."""
    result = await db.execute(select(User).where(User.id == target_user_id))
    target = result.scalar_one_or_none()
    if target is None or target.role != UserRole.ADMIN.value:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Admin not found.")

    target.role = UserRole.USER.value
    await record_audit_log(
        db,
        action="role_changed",
        actor_user_id=actor.id,
        target_type="user",
        target_id=str(target.id),
        details={"new_role": UserRole.USER.value},
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(target)
    return target


async def get_global_settings(db: AsyncSession) -> GlobalSettingsRead:
    """Read super-admin global settings with defaults."""
    result = await db.execute(select(PlatformSetting))
    items = {row.key: row.value for row in result.scalars().all()}
    return GlobalSettingsRead(
        daily_ai_limit_per_user=int(
            items.get("daily_ai_limit_per_user", settings.daily_ai_limit_per_user)
        ),
        open_registration=items.get("open_registration", "false").lower() == "true",
    )


async def update_global_settings(
    db: AsyncSession,
    actor: User,
    payload: GlobalSettingsUpdate,
    ip_address: str | None = None,
) -> GlobalSettingsRead:
    """Upsert global settings and record audit entry."""
    updates: dict[str, str] = {}
    if payload.daily_ai_limit_per_user is not None:
        updates["daily_ai_limit_per_user"] = str(payload.daily_ai_limit_per_user)
    if payload.open_registration is not None:
        updates["open_registration"] = "true" if payload.open_registration else "false"

    for key, value in updates.items():
        existing = await db.get(PlatformSetting, key)
        if existing is None:
            db.add(PlatformSetting(key=key, value=value))
        else:
            existing.value = value

    await record_audit_log(
        db,
        action="settings_updated",
        actor_user_id=actor.id,
        target_type="platform_settings",
        details=updates,
        ip_address=ip_address,
    )
    await db.commit()
    return await get_global_settings(db)


async def delete_user_account_and_data(
    db: AsyncSession, user: User, ip_address: str | None = None
) -> None:
    """Delete a user's uploaded CV files from disk and remove their account."""
    if user.role == UserRole.SUPER_ADMIN.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Super admin account cannot self-delete.",
        )

    docs_result = await db.execute(select(CVDocument).where(CVDocument.user_id == user.id))
    for doc in docs_result.scalars().all():
        file_path = Path(doc.storage_path)
        if file_path.exists():
            file_path.unlink(missing_ok=True)

    user_id_str = str(user.id)
    await record_audit_log(
        db,
        action="account_deleted",
        actor_user_id=None,
        target_type="user",
        target_id=user_id_str,
        details={"email": user.email},
        ip_address=ip_address,
    )
    await db.delete(user)
    await db.commit()
