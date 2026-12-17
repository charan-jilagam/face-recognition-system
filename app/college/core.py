"""Small shared pieces: clock, passwords, tokens, geo math, limits, audit."""

from __future__ import annotations

import hashlib
import math
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy.orm import Session

from app.college import settings
from app.college.models import AuditLog, User

_hasher = PasswordHasher()
_DUMMY_HASH = _hasher.hash("not-a-real-password")


class AppError(Exception):
    """An expected failure that maps directly to an HTTP error response."""

    def __init__(self, status: int, code: str, message: str, extra: Optional[dict] = None) -> None:
        super().__init__(message)
        self.status, self.code, self.message, self.extra = status, code, message, extra or {}


def _server_time() -> datetime:
    return datetime.now(ZoneInfo(settings.TIMEZONE_NAME))


def now_local() -> datetime:
    """Server time as naive Asia/Kolkata wall time (how timestamps are stored)."""
    return _server_time().replace(tzinfo=None)


def iso_local(value: Optional[datetime]) -> Optional[str]:
    return value.replace(tzinfo=ZoneInfo(settings.TIMEZONE_NAME)).isoformat(timespec="seconds") if value else None


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in metres."""
    radius = 6_371_008.8
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi, d_lambda = phi2 - phi1, math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(min(1.0, a)))


def check_password_strength(password: str) -> None:
    if len(password) < 8 or len(password) > 128:
        raise AppError(422, "WEAK_PASSWORD", "Password must be 8 to 128 characters long.")
    if not (any(c.isalpha() for c in password) and any(c.isdigit() for c in password)):
        raise AppError(422, "WEAK_PASSWORD", "Password must contain at least one letter and one number.")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, hashed: Optional[str]) -> bool:
    """Constant-work check: an unknown account still costs one hash verification."""
    try:
        _hasher.verify(hashed or _DUMMY_HASH, password)
    except (VerificationError, InvalidHashError):
        return False
    return hashed is not None


def temporary_password() -> str:
    return f"{secrets.token_urlsafe(9)}7a"


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def create_token(user: User) -> str:
    issued = datetime.now(timezone.utc)
    claims = {
        "sub": str(user.id),
        "ver": user.token_version,
        "iat": issued,
        "exp": issued + timedelta(minutes=settings.SESSION_MINUTES),
    }
    return jwt.encode(claims, settings.jwt_secret(), algorithm="HS256")


def decode_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, settings.jwt_secret(), algorithms=["HS256"], options={"require": ["exp", "sub"]})
    except jwt.ExpiredSignatureError:
        raise AppError(401, "SESSION_EXPIRED", "Your session has expired. Please sign in again.") from None
    except jwt.InvalidTokenError:
        raise AppError(401, "UNAUTHENTICATED", "Please sign in to continue.") from None


class RateLimiter:
    """In-memory sliding window. Per process: see README for multi-worker notes."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window_seconds: int = 60) -> None:
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] <= now - window_seconds:
                hits.popleft()
            if len(hits) >= limit:
                raise AppError(429, "RATE_LIMITED", "Too many attempts. Please wait a minute and try again.")
            hits.append(now)

    def reset(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)


def audit(
    db: Session,
    actor: Optional[User],
    action: str,
    entity: str = "",
    entity_id: Any = "",
    old: Optional[dict] = None,
    new: Optional[dict] = None,
    reason: str = "",
    ip: str = "",
) -> None:
    """Queue an audit entry; it commits with the caller's transaction."""
    db.add(
        AuditLog(
            at=now_local(),
            actor_id=actor.id if actor else None,
            actor_label=f"{actor.person.name} ({actor.person.person_code})" if actor else "system",
            action=action,
            entity=entity,
            entity_id=str(entity_id),
            old_value=old,
            new_value=new,
            reason=reason,
            ip_address=ip,
        )
    )
