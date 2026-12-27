"""Staff sessions: Argon2id password hashes and opaque, revocable, server-side sessions.

Only a SHA-256 digest of the session token is stored, so a database leak does not leak sessions.
Unsafe methods also need the session's CSRF token in a header.
"""

import hashlib
import secrets
import threading
import time
from collections import defaultdict
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import SAFE_METHODS, get_db
from app.errors import AppError
from app.models import Role, User, UserSession

COOKIE_NAME = "cpo_session"
CSRF_HEADER = "X-CSRF-Token"
_hasher = PasswordHasher()
# Verified when a username is unknown, so both failures cost the same time.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


class LoginThrottle:
    """Caps failed sign-ins per client and username. In memory, so the cap is per instance."""

    def __init__(self, limit: int = 8, window_seconds: int = 300) -> None:
        self.limit = limit
        self.window = window_seconds
        self._failures: dict[str, list[float]] = defaultdict(list)
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        cutoff = time.monotonic() - self.window
        with self._lock:
            recent = [t for t in self._failures.get(key, []) if t > cutoff]
            if recent:
                self._failures[key] = recent
            else:
                self._failures.pop(key, None)
        if len(recent) >= self.limit:
            raise AppError(
                429, "too_many_attempts", "Too many failed sign-ins. Try again in five minutes."
            )

    def fail(self, key: str) -> None:
        with self._lock:
            self._failures[key].append(time.monotonic())

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)


login_throttle = LoginThrottle()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def sign_in(db: Session, response: Response, username: str, password: str) -> UserSession:
    user = db.scalar(select(User).where(User.username == username.strip().lower()))
    stored_hash = user.password_hash if user and user.password_hash else _DUMMY_HASH
    try:
        valid = _hasher.verify(stored_hash, password)
    except (VerificationError, InvalidHashError):
        valid = False
    if not valid or user is None or user.password_hash is None:
        raise AppError(401, "invalid_credentials", "That username and password do not match.")

    now = datetime.now(UTC)
    db.execute(delete(UserSession).where(UserSession.expires_at < now))
    token = secrets.token_urlsafe(32)
    lifetime = timedelta(hours=get_settings().session_ttl_hours)
    session = UserSession(
        token_hash=_digest(token),
        user_id=user.id,
        csrf_token=secrets.token_urlsafe(32),
        expires_at=now + lifetime,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=int(lifetime.total_seconds()),
        httponly=True,
        secure=get_settings().cookie_secure,
        samesite="lax",
        path="/",
    )
    return session


def optional_session(request: Request, db: Session = Depends(get_db)) -> UserSession | None:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    return db.scalar(
        select(UserSession).where(
            UserSession.token_hash == _digest(token), UserSession.expires_at > datetime.now(UTC)
        )
    )


def optional_user(session: UserSession | None = Depends(optional_session)) -> User | None:
    return session.user if session else None


def require_staff(
    request: Request, session: UserSession | None = Depends(optional_session)
) -> UserSession:
    """Every write endpoint depends on this, directly or through require_role."""
    if session is None:
        raise AppError(
            401, "sign_in_required", "The public demo is read-only. Staff sign-in is required."
        )
    if request.method not in SAFE_METHODS and not secrets.compare_digest(
        request.headers.get(CSRF_HEADER, ""), session.csrf_token
    ):
        raise AppError(403, "csrf_failed", "This request could not be verified. Reload the page.")
    return session


def require_role(*roles: Role):
    def dependency(session: UserSession = Depends(require_staff)) -> User:
        if session.user.role not in roles:
            allowed = " or ".join(r.value for r in roles)
            raise AppError(403, "forbidden", f"This action needs the {allowed} role.")
        return session.user

    return dependency
