"""Security utilities: password hashing, JWT tokens, TOTP 2FA, and login rate limiting."""

import time
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any

import bcrypt
import jwt
import pyotp

from app.core.config import settings


class UserRole(StrEnum):
    """Role hierarchy defined by the platform specification."""

    SUPER_ADMIN = "super_admin"
    ADMIN = "admin"
    USER = "user"


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


def create_access_token(
    subject: str,
    role: UserRole | str,
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed JWT access token."""
    now = datetime.now(UTC)
    expire = now + (expires_delta or timedelta(minutes=settings.access_token_expire_minutes))
    payload: dict[str, Any] = {
        "sub": subject,
        "role": str(role),
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT access token."""
    return jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])


def generate_totp_secret() -> str:
    """Generate a new Base32 TOTP secret for admin 2FA."""
    return pyotp.random_base32()


def get_totp_provisioning_uri(secret: str, email: str) -> str:
    """Return an otpauth:// URI suitable for authenticator apps."""
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name=settings.app_name)


def verify_totp_code(secret: str, code: str) -> bool:
    """Verify a 6-digit TOTP code with +/- 1 step window tolerance."""
    totp = pyotp.TOTP(secret)
    return totp.verify(code.strip(), valid_window=1)


class LoginRateLimiter:
    """Sliding-window rate limiter for login attempts keyed by client/email."""

    def __init__(self, max_attempts: int = 5, window_seconds: int = 300) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._attempts: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, key: str, now: float) -> deque[float]:
        q = self._attempts[key]
        cutoff = now - self.window_seconds
        while q and q[0] < cutoff:
            q.popleft()
        return q

    def is_blocked(self, key: str) -> bool:
        """Return True if key has exceeded max_attempts within the active window."""
        now = time.monotonic()
        q = self._prune(key, now)
        return len(q) >= self.max_attempts

    def record_failure(self, key: str) -> None:
        """Record a failed login attempt for key."""
        now = time.monotonic()
        q = self._prune(key, now)
        q.append(now)

    def reset(self, key: str) -> None:
        """Clear recorded failures on successful login."""
        self._attempts.pop(key, None)


login_rate_limiter = LoginRateLimiter()
