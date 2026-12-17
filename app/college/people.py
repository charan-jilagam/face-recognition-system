"""Account and profile management for students, faculty, staff and admins."""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.college.core import AppError, audit, hash_password, now_local
from app.college.models import (
    ADMIN,
    FACULTY,
    STAFF,
    STUDENT,
    AcademicYear,
    Department,
    Faculty,
    FaceEmbedding,
    Person,
    Staff,
    Student,
    User,
)

CODE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]{0,39}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^(\+?[0-9 \-]{7,18})?$")
PROFILE_MODELS = {STUDENT: Student, FACULTY: Faculty, STAFF: Staff}
PROFILE_FIELDS = {
    STUDENT: ("department_id", "joining_date", "roll_number", "course", "year", "section", "academic_year_id"),
    FACULTY: ("department_id", "joining_date", "designation"),
    STAFF: ("department_id", "joining_date", "designation"),
}


def embedding_counts(db: Session, person_ids: list[int]) -> dict[int, int]:
    rows = db.execute(
        select(FaceEmbedding.person_id, func.count())
        .where(FaceEmbedding.person_id.in_(person_ids))
        .group_by(FaceEmbedding.person_id)
    )
    return {person_id: count for person_id, count in rows}


def serialize_users(db: Session, users: list[User]) -> list[dict[str, Any]]:
    """Public representation. Never includes embeddings, paths or hashes."""
    counts = embedding_counts(db, [u.person_id for u in users])
    departments = {d.id: d.name for d in db.scalars(select(Department))}
    result = []
    for user in users:
        profile = user.profile
        item: dict[str, Any] = {
            "id": user.id,
            "code": user.person.person_code,
            "name": user.person.name,
            "email": user.email,
            "phone": user.phone,
            "role": user.role,
            "is_active": user.is_active,
            "face_enrolled": counts.get(user.person_id, 0) > 0,
            "face_images": counts.get(user.person_id, 0),
            "consent_at": user.consent_at.isoformat(timespec="seconds") if user.consent_at else None,
        }
        if profile:
            for field in PROFILE_FIELDS[user.role]:
                value = getattr(profile, field)
                item[field] = value.isoformat() if isinstance(value, date) else value
            item["department"] = departments.get(profile.department_id)
        result.append(item)
    return result


def get_member(db: Session, user_id: int, role: Optional[str] = None) -> User:
    user = db.get(User, user_id)
    if user is None or (role and user.role != role):
        raise AppError(404, "NOT_FOUND", "No such record.")
    return user


def _clean(data: dict[str, Any]) -> dict[str, Any]:
    cleaned = {k: v.strip() if isinstance(v, str) else v for k, v in data.items()}
    if "email" in cleaned:
        cleaned["email"] = (cleaned["email"] or "").lower()
        if not EMAIL_RE.match(cleaned["email"]):
            raise AppError(422, "INVALID_EMAIL", "Enter a valid email address.")
    if "phone" in cleaned and not PHONE_RE.match(cleaned["phone"] or ""):
        raise AppError(422, "INVALID_PHONE", "Enter a valid phone number.")
    if "name" in cleaned and not (1 <= len(cleaned["name"] or "") <= 120):
        raise AppError(422, "INVALID_NAME", "Name is required (120 characters at most).")
    return cleaned


def _check_references(db: Session, data: dict[str, Any]) -> None:
    if data.get("department_id") and db.get(Department, data["department_id"]) is None:
        raise AppError(422, "INVALID_DEPARTMENT", "That department does not exist.")
    if data.get("academic_year_id") and db.get(AcademicYear, data["academic_year_id"]) is None:
        raise AppError(422, "INVALID_ACADEMIC_YEAR", "That academic year does not exist.")


def _check_unique(db: Session, data: dict[str, Any], user_id: Optional[int]) -> None:
    email = data.get("email")
    if email and db.scalar(select(User.id).where(User.email == email, User.id != (user_id or 0))):
        raise AppError(409, "DUPLICATE_EMAIL", "That email address is already in use.")
    roll = data.get("roll_number")
    if roll and db.scalar(
        select(Student.user_id).where(func.lower(Student.roll_number) == roll.lower(), Student.user_id != (user_id or 0))
    ):
        raise AppError(409, "DUPLICATE_ROLL_NUMBER", "That roll number is already assigned.")


def create_account(db: Session, actor: Optional[User], role: str, data: dict[str, Any], password: str) -> User:
    """Create login + profile, adopting an unlinked gallery person with the same code."""
    data = _clean(data)
    code = (data.get("code") or "").strip()
    if not CODE_RE.match(code):
        raise AppError(422, "INVALID_CODE", "ID may use letters, digits, '-' and '_' only (40 at most).")
    if role == STUDENT and not data.get("roll_number"):
        raise AppError(422, "ROLL_REQUIRED", "Roll number is required.")
    _check_references(db, data)
    _check_unique(db, data, None)

    person = db.scalar(select(Person).where(func.lower(Person.person_code) == code.lower()))
    adopted = person is not None
    if person is None:
        person = Person(person_code=code, name=data["name"], created_at=now_local().astimezone().isoformat())
        db.add(person)
        db.flush()
    elif db.scalar(select(User.id).where(User.person_id == person.id)):
        raise AppError(409, "DUPLICATE_ID", "That ID is already assigned to another account.")
    else:
        person.name = data["name"]

    user = User(
        person=person,
        email=data["email"],
        phone=data.get("phone") or "",
        role=role,
        password_hash=hash_password(password),
        created_at=now_local(),
    )
    if role != ADMIN:
        profile = PROFILE_MODELS[role](**{k: data[k] for k in PROFILE_FIELDS[role] if data.get(k) is not None})
        setattr(user, role.lower(), profile)
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise AppError(409, "DUPLICATE", "A record with the same ID, email or roll number exists.") from None
    audit(db, actor, "user.create", "user", user.id, new={"code": code, "role": role, "adopted_gallery": adopted})
    return user


def update_account(db: Session, actor: User, user: User, data: dict[str, Any]) -> User:
    data = _clean(data)
    _check_references(db, data)
    _check_unique(db, data, user.id)
    before = serialize_users(db, [user])[0]
    if "name" in data:
        user.person.name = data["name"]
    for field in ("email", "phone"):
        if field in data:
            setattr(user, field, data[field] or "")
    if user.profile:
        for field in PROFILE_FIELDS[user.role]:
            if field not in data:
                continue
            if field == "roll_number" and not data[field]:
                raise AppError(422, "ROLL_REQUIRED", "Roll number is required.")
            value = data[field]
            if value is None and field in ("course", "section", "designation"):
                value = ""
            setattr(user.profile, field, value)
    if "is_active" in data and data["is_active"] is not None:
        set_active(db, actor, user, data["is_active"])
    db.flush()
    after = serialize_users(db, [user])[0]
    changed = [k for k in after if after[k] != before.get(k)]
    if changed:
        audit(db, actor, "user.update", "user", user.id,
              old={k: before.get(k) for k in changed}, new={k: after[k] for k in changed})
    return user


def set_active(db: Session, actor: User, user: User, active: bool) -> None:
    if user.is_active == active:
        return
    if not active and user.id == actor.id:
        raise AppError(422, "SELF_DEACTIVATION", "You cannot deactivate your own account.")
    user.is_active = active
    user.deactivated_at = None if active else now_local()
    user.token_version += 1  # ends every existing session
    audit(db, actor, "user.activate" if active else "user.deactivate", "user", user.id,
          old={"is_active": not active}, new={"is_active": active})
