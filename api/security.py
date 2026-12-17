"""Authentication and role dependencies for the attendance endpoints."""

from __future__ import annotations

from typing import Iterator, Optional

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.college import settings
from app.college.core import AppError, decode_token
from app.college.face import FaceService
from app.college.models import ADMIN, User

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def get_db(request: Request) -> Iterator[Session]:
    with request.app.state.sessions() as session:
        yield session


def get_faces(request: Request) -> FaceService:
    return request.app.state.faces


def client_ip(request: Request) -> str:
    return request.client.host if request.client else ""


def authenticate(request: Request, db: Session) -> User:
    """Resolve the session from the httpOnly cookie or a Bearer token."""
    header = request.headers.get("authorization", "")
    token: Optional[str] = header[7:] if header.lower().startswith("bearer ") else None
    if token is None:
        token = request.cookies.get(settings.COOKIE_NAME)
        # CSRF defence in depth on top of SameSite=Strict: cross-site forms
        # cannot set custom headers.
        if token and request.method not in SAFE_METHODS and "x-requested-with" not in request.headers:
            raise AppError(403, "CSRF", "Missing X-Requested-With header.")
    if not token:
        raise AppError(401, "UNAUTHENTICATED", "Please sign in to continue.")
    claims = decode_token(token)
    user = db.get(User, int(claims["sub"]))
    if user is None or claims.get("ver") != user.token_version:
        raise AppError(401, "SESSION_EXPIRED", "Your session has ended. Please sign in again.")
    if not user.is_active:
        raise AppError(403, "ACCOUNT_INACTIVE", "Account inactive.")
    return user


def current_user_any(request: Request, db: Session = Depends(get_db)) -> User:
    """For the few routes usable while a password change is pending."""
    return authenticate(request, db)


def current_user(user: User = Depends(current_user_any)) -> User:
    if user.must_change_password:
        raise AppError(403, "PASSWORD_CHANGE_REQUIRED", "Change your temporary password first.")
    return user


def require_roles(*roles: str):
    def dependency(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise AppError(403, "FORBIDDEN", "You do not have access to this resource.")
        return user

    return dependency


require_admin = require_roles(ADMIN)
