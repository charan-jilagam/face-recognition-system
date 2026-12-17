"""Login, logout, current user and password changes."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from api.college_schemas import ChangePasswordIn, LoginIn, OtpRequestIn, OtpResetIn, ResetPasswordIn
from api.security import authenticate, client_ip, current_user_any, get_db
from app.college import mailer, notify, settings
from app.college.core import (
    AppError,
    audit,
    check_password_strength,
    create_token,
    hash_password,
    now_local,
    sha256_hex,
    verify_password,
)
from app.college.models import EmailOtp, PasswordResetToken, Person, User
from app.college.people import serialize_users

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _set_cookie(request: Request, response: Response, token: str) -> None:
    secure = request.url.scheme == "https" if settings.COOKIE_SECURE == "auto" else settings.COOKIE_SECURE == "1"
    response.set_cookie(settings.COOKIE_NAME, token, max_age=settings.SESSION_MINUTES * 60,
                        httponly=True, secure=secure, samesite="strict", path="/")


def _me(db: Session, user: User) -> dict:
    return {**serialize_users(db, [user])[0], "must_change_password": user.must_change_password}


def _find(db: Session, identifier: str):
    return db.scalar(
        select(User).join(Person, User.person_id == Person.id)
        .where((User.email == identifier) | (func.lower(Person.person_code) == identifier))
    )


def _otp_hash(user_id: int, code: str) -> str:
    return hmac.new(settings.jwt_secret().encode(), f"{user_id}:{code}".encode(), hashlib.sha256).hexdigest()


@router.get("/options")
def options() -> dict:
    return {"email_otp": mailer.configured()}


@router.post("/otp/request")
def otp_request(body: OtpRequestIn, request: Request, db: Session = Depends(get_db)) -> dict:
    """Same answer whether or not the account exists."""
    identifier = body.identifier.strip().lower()
    limiter = request.app.state.limiter
    limiter.check(f"otp-ip:{client_ip(request)}", 30, 900)
    limiter.check(f"otp:{identifier}", 3, 900)
    user = _find(db, identifier)
    if user and user.is_active:
        db.execute(delete(EmailOtp).where(EmailOtp.user_id == user.id))
        code = f"{secrets.randbelow(1_000_000):06d}"
        db.add(EmailOtp(user_id=user.id, code_hash=_otp_hash(user.id, code), attempts=0,
                        expires_at=now_local() + timedelta(minutes=10)))
        audit(db, user, "auth.otp_requested", "user", user.id, ip=client_ip(request))
        db.commit()
        notify.otp_email(request.app.state.mailer, user, code)
    return {"message": "If that account exists, a 6-digit code has been emailed to it."}


@router.post("/otp/reset")
def otp_reset(body: OtpResetIn, request: Request, db: Session = Depends(get_db)) -> dict:
    request.app.state.limiter.check(f"otp-reset:{client_ip(request)}", 20, 900)
    wrong = AppError(400, "INVALID_CODE", "That code is wrong or has expired. Request a new one.")
    check_password_strength(body.new_password)
    user = _find(db, body.identifier.strip().lower())
    entry = user and db.scalar(select(EmailOtp).where(EmailOtp.user_id == user.id, EmailOtp.used_at.is_(None)))
    if not entry or not user.is_active or entry.expires_at < now_local() or entry.attempts >= 5:
        raise wrong
    if not hmac.compare_digest(entry.code_hash, _otp_hash(user.id, body.code)):
        entry.attempts += 1
        db.commit()
        raise wrong
    entry.used_at = now_local()
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.token_version += 1
    audit(db, user, "auth.otp_reset", "user", user.id, ip=client_ip(request))
    db.commit()
    return {"message": "Password updated. You can sign in now."}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    identifier = body.identifier.strip().lower()
    limiter = request.app.state.limiter
    # Campus users often share one public IP, so the per-IP ceiling is high.
    limiter.check(f"login-ip:{client_ip(request)}", 120)
    key = f"login:{client_ip(request)}:{identifier}"
    limiter.check(key, 6, 300)

    user = db.scalar(
        select(User).join(Person, User.person_id == Person.id)
        .where((User.email == identifier) | (func.lower(Person.person_code) == identifier))
    )
    if not verify_password(body.password, user.password_hash if user else None):
        audit(db, None, "auth.login_failed", new={"identifier": identifier[:80]}, ip=client_ip(request))
        db.commit()
        raise AppError(401, "BAD_CREDENTIALS", "Incorrect ID/email or password.")
    if not user.is_active:
        raise AppError(403, "ACCOUNT_INACTIVE", "Account inactive. Contact the administrator.")

    limiter.reset(key)
    user.last_login_at = now_local()
    token = create_token(user)
    audit(db, user, "auth.login", "user", user.id, ip=client_ip(request))
    db.commit()
    _set_cookie(request, response, token)
    return {"access_token": token, "token_type": "bearer", "user": _me(db, user)}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    """Revokes every session of the account, then clears the cookie."""
    try:
        user = authenticate(request, db)
    except AppError:
        user = None
    if user:
        user.token_version += 1
        audit(db, user, "auth.logout", "user", user.id, ip=client_ip(request))
        db.commit()
    response.delete_cookie(settings.COOKIE_NAME, path="/")
    return {"message": "Signed out."}


@router.get("/me")
def me(user: User = Depends(current_user_any), db: Session = Depends(get_db)) -> dict:
    return _me(db, user)


@router.post("/change-password")
def change_password(body: ChangePasswordIn, request: Request, response: Response,
                    user: User = Depends(current_user_any), db: Session = Depends(get_db)) -> dict:
    request.app.state.limiter.check(f"password:{user.id}", 6, 300)
    if not verify_password(body.current_password, user.password_hash):
        raise AppError(422, "BAD_CREDENTIALS", "Current password is incorrect.")
    if body.new_password == body.current_password:
        raise AppError(422, "WEAK_PASSWORD", "Choose a password different from the current one.")
    check_password_strength(body.new_password)
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.token_version += 1
    audit(db, user, "auth.change_password", "user", user.id, ip=client_ip(request))
    db.commit()
    _set_cookie(request, response, create_token(user))
    return _me(db, user)


@router.post("/reset-password")
def reset_password(body: ResetPasswordIn, request: Request, db: Session = Depends(get_db)) -> dict:
    """Redeem a one-time link issued by an administrator."""
    request.app.state.limiter.check(f"reset:{client_ip(request)}", 10, 300)
    entry = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == sha256_hex(body.token.encode())))
    if entry is None or entry.used_at or entry.expires_at < now_local():
        raise AppError(400, "INVALID_RESET_TOKEN", "This reset link is invalid or has expired.")
    check_password_strength(body.new_password)
    user = db.get(User, entry.user_id)
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.token_version += 1
    entry.used_at = now_local()
    audit(db, user, "auth.reset_password", "user", user.id, ip=client_ip(request))
    db.commit()
    return {"message": "Password updated. You can sign in now."}
