"""Departments, academic years, holidays, policies, location, users and audit."""

from __future__ import annotations

import os

import secrets
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.college_schemas import (
    AcademicYearIn,
    ActiveIn,
    AdminCreate,
    DepartmentIn,
    HolidayIn,
    LocationIn,
    SettingsIn,
)
from api.routers.people import paginate
from api.security import client_ip, current_user, get_db, get_faces, require_admin
from app.college import mailer, attendance, people
from app.college.core import AppError, audit, iso_local, now_local, sha256_hex, temporary_password
from app.college.face import FaceService
from app.college.models import (
    EmailLog,
    ADMIN,
    AcademicYear,
    AttendanceAttempt,
    AuditLog,
    Department,
    Faculty,
    Holiday,
    PasswordResetToken,
    Person,
    Staff,
    Student,
    User,
)

router = APIRouter(prefix="/api", tags=["administration"])
RESET_LINK_MINUTES = 30


def _commit_unique(db: Session, message: str) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppError(409, "DUPLICATE", message) from None


# -- departments -------------------------------------------------------------


def _department(row: Department, members: int = 0) -> dict:
    return {"id": row.id, "code": row.code, "name": row.name, "is_active": row.is_active, "members": members}


@router.get("/departments")
def departments(_: User = Depends(require_admin), db: Session = Depends(get_db)) -> list[dict]:
    counts: dict[int, int] = {}
    for model in (Student, Faculty, Staff):
        for key, count in db.execute(select(model.department_id, func.count()).group_by(model.department_id)):
            counts[key] = counts.get(key, 0) + count
    return [_department(d, counts.get(d.id, 0)) for d in db.scalars(select(Department).order_by(Department.name))]


@router.post("/departments", status_code=201)
def add_department(body: DepartmentIn, actor: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    row = Department(**body.model_dump())
    db.add(row)
    _commit_unique(db, "A department with that code or name already exists.")
    audit(db, actor, "department.create", "department", row.id, new=body.model_dump())
    db.commit()
    return _department(row)


@router.put("/departments/{item_id}")
def edit_department(item_id: int, body: DepartmentIn, actor: User = Depends(require_admin),
                    db: Session = Depends(get_db)) -> dict:
    row = db.get(Department, item_id)
    if row is None:
        raise AppError(404, "NOT_FOUND", "No such department.")
    old = _department(row)
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    audit(db, actor, "department.update", "department", row.id, old=old, new=body.model_dump())
    _commit_unique(db, "A department with that code or name already exists.")
    return _department(row)


@router.delete("/departments/{item_id}")
def remove_department(item_id: int, actor: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    row = db.get(Department, item_id)
    if row is None:
        raise AppError(404, "NOT_FOUND", "No such department.")
    old = _department(row)
    audit(db, actor, "department.delete", "department", item_id, old=old)
    db.delete(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppError(409, "IN_USE", "Members belong to this department. Mark it inactive instead.") from None
    return {"message": "Department deleted."}


# -- academic years and holidays ---------------------------------------------


def _year(row: AcademicYear) -> dict:
    return {"id": row.id, "name": row.name, "start_date": row.start_date.isoformat(),
            "end_date": row.end_date.isoformat(), "is_current": row.is_current}


@router.get("/academic-years")
def years(_: User = Depends(require_admin), db: Session = Depends(get_db)) -> list[dict]:
    return [_year(y) for y in db.scalars(select(AcademicYear).order_by(AcademicYear.start_date.desc()))]


@router.post("/academic-years", status_code=201)
def add_year(body: AcademicYearIn, actor: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    if body.end_date <= body.start_date:
        raise AppError(422, "INVALID_RANGE", "The end date must be after the start date.")
    if body.is_current:
        db.execute(update(AcademicYear).values(is_current=False))
    row = AcademicYear(**body.model_dump())
    db.add(row)
    _commit_unique(db, "That academic year already exists.")
    audit(db, actor, "academic_year.create", "academic_year", row.id, new=_year(row))
    db.commit()
    return _year(row)


@router.put("/academic-years/{item_id}/current")
def set_current_year(item_id: int, actor: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    row = db.get(AcademicYear, item_id)
    if row is None:
        raise AppError(404, "NOT_FOUND", "No such academic year.")
    db.execute(update(AcademicYear).values(is_current=False))
    db.execute(update(AcademicYear).where(AcademicYear.id == item_id).values(is_current=True))
    audit(db, actor, "academic_year.set_current", "academic_year", item_id)
    db.commit()
    db.refresh(row)
    return _year(row)


@router.get("/holidays")
def holidays(_: User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    return [{"day": h.day.isoformat(), "name": h.name} for h in db.scalars(select(Holiday).order_by(Holiday.day))]


@router.post("/holidays", status_code=201)
def add_holiday(body: HolidayIn, actor: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    db.add(Holiday(day=body.day, name=body.name))
    audit(db, actor, "holiday.create", "holiday", body.day, new={"name": body.name})
    _commit_unique(db, "A holiday is already set for that date.")
    return {"day": body.day.isoformat(), "name": body.name}


@router.delete("/holidays/{day}")
def remove_holiday(day: date, actor: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    row = db.get(Holiday, day)
    if row is None:
        raise AppError(404, "NOT_FOUND", "No holiday on that date.")
    audit(db, actor, "holiday.delete", "holiday", day, old={"name": row.name})
    db.delete(row)
    db.commit()
    return {"message": "Holiday removed."}


# -- policy settings ---------------------------------------------------------


def _settings(db: Session) -> dict:
    row = attendance.get_settings(db)
    return {
        "opens_at": row.opens_at, "late_after": row.late_after, "closes_at": row.closes_at,
        "weekly_off": sorted(attendance.weekly_off(row)), "max_gps_accuracy_m": row.max_gps_accuracy_m,
        "allow_outside_campus": row.allow_outside_campus,
        "similarity_threshold": row.similarity_threshold, "face_retention_days": row.face_retention_days,
        "attempt_retention_days": row.attempt_retention_days,
        "track_employee_location": row.track_employee_location,
    }


@router.get("/settings")
def read_settings(_: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    return _settings(db)


@router.put("/settings")
def write_settings(body: SettingsIn, actor: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    if not body.opens_at <= body.late_after <= body.closes_at or body.opens_at == body.closes_at:
        raise AppError(422, "INVALID_HOURS", "Times must run: opens, then late after, then closes.")
    if any(d < 0 or d > 6 for d in body.weekly_off):
        raise AppError(422, "INVALID_WEEKDAY", "Weekdays are numbered 0 (Monday) to 6 (Sunday).")
    old = _settings(db)
    row = attendance.get_settings(db)
    for key, value in body.model_dump().items():
        setattr(row, key, ",".join(map(str, sorted(set(value)))) if key == "weekly_off" else value)
    audit(db, actor, "settings.update", "settings", 1, old=old, new=body.model_dump())
    db.commit()
    return _settings(db)


@router.post("/settings/run-retention")
def run_retention(actor: User = Depends(require_admin), db: Session = Depends(get_db),
                  faces: FaceService = Depends(get_faces)) -> dict:
    """Apply the retention rules now (also applied at server start)."""
    rules = attendance.get_settings(db)
    erased = faces.purge_expired(db, rules.face_retention_days)
    cutoff = now_local() - timedelta(days=rules.attempt_retention_days)
    attempts = db.execute(delete(AttendanceAttempt).where(AttendanceAttempt.attempted_at < cutoff)).rowcount
    pings = attendance.purge_pings(db, rules.attempt_retention_days)
    audit(db, actor, "retention.run", new={"face_profiles_erased": erased, "attempts_deleted": attempts})
    db.commit()
    return {"face_profiles_erased": erased, "attempts_deleted": attempts}


# -- college location --------------------------------------------------------


def _location(db: Session) -> dict:
    row = attendance.get_location(db)
    return {"name": row.name, "address": row.address, "latitude": row.latitude, "longitude": row.longitude,
            "radius_m": row.radius_m, "is_enabled": row.is_enabled,
            "max_gps_accuracy_m": attendance.get_settings(db).max_gps_accuracy_m,
            "updated_at": iso_local(row.updated_at)}


@router.get("/config")
def client_config(_: User = Depends(current_user)) -> dict:
    """Settings the browser needs. A maps key is public by nature; restrict it in Google Cloud."""
    return {"google_maps_api_key": os.getenv("GOOGLE_MAPS_API_KEY", "").strip()}


@router.get("/location")
def read_location(_: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return _location(db)


@router.put("/location")
def write_location(body: LocationIn, request: Request, actor: User = Depends(require_admin),
                   db: Session = Depends(get_db)) -> dict:
    old = _location(db)
    row = attendance.get_location(db)
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    row.updated_at = now_local()
    audit(db, actor, "location.update", "location", 1, old=old, new=body.model_dump(), ip=client_ip(request))
    db.commit()
    return _location(db)


@router.get("/location/validate")
def validate_location(latitude: float = Query(ge=-90, le=90), longitude: float = Query(ge=-180, le=180),
                      accuracy: float = Query(ge=0), _: User = Depends(current_user),
                      db: Session = Depends(get_db)) -> dict:
    """Preview only; marking attendance repeats this check itself."""
    return attendance.check_location(db, latitude, longitude, accuracy)


# -- user accounts -----------------------------------------------------------


@router.get("/users")
def users(q: str = "", role: Optional[str] = None, active: Optional[bool] = None,
          page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
          _: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    query = select(User).join(Person, User.person_id == Person.id).order_by(Person.name, User.id)
    if q:
        like = f"%{q.strip()}%"
        query = query.where(or_(Person.name.ilike(like), Person.person_code.ilike(like), User.email.ilike(like)))
    if role:
        query = query.where(User.role == role)
    if active is not None:
        query = query.where(User.is_active.is_(active))
    total, items = paginate(db, query, page, page_size)
    data = people.serialize_users(db, items)
    for item, user in zip(data, items):
        item["last_login_at"] = iso_local(user.last_login_at)
    return {"items": data, "total": total, "page": page, "page_size": page_size}


@router.post("/users", status_code=201)
def add_admin(body: AdminCreate, actor: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    password = temporary_password()
    user = people.create_account(db, actor, ADMIN, body.model_dump(), password)
    db.commit()
    return {**people.serialize_users(db, [user])[0], "temporary_password": password}


@router.put("/users/{user_id}/status")
def user_status(user_id: int, body: ActiveIn, actor: User = Depends(require_admin),
                db: Session = Depends(get_db)) -> dict:
    user = people.get_member(db, user_id)
    people.set_active(db, actor, user, body.is_active)
    db.commit()
    return people.serialize_users(db, [user])[0]


@router.post("/users/{user_id}/reset-password")
def issue_reset(user_id: int, request: Request, actor: User = Depends(require_admin),
                db: Session = Depends(get_db)) -> dict:
    """Return a single-use token; sessions of the account end immediately."""
    user = people.get_member(db, user_id)
    token = secrets.token_urlsafe(32)
    db.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == user.id))
    db.add(PasswordResetToken(user_id=user.id, token_hash=sha256_hex(token.encode()),
                              expires_at=now_local() + timedelta(minutes=RESET_LINK_MINUTES)))
    if user.id != actor.id:
        user.token_version += 1
    audit(db, actor, "user.reset_password", "user", user.id, ip=client_ip(request))
    db.commit()
    return {"reset_token": token, "expires_in_minutes": RESET_LINK_MINUTES}


# -- audit log ---------------------------------------------------------------


@router.get("/audit-logs")
def audit_logs(action: str = "", page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
               _: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    query = select(AuditLog).order_by(AuditLog.id.desc())
    if action:
        query = query.where(AuditLog.action.startswith(action))
    total, rows = paginate(db, query, page, page_size)
    return {"total": total, "page": page, "page_size": page_size, "items": [
        {"id": r.id, "at": iso_local(r.at), "actor": r.actor_label, "action": r.action, "entity": r.entity,
         "entity_id": r.entity_id, "old": r.old_value, "new": r.new_value, "reason": r.reason,
         "ip": r.ip_address} for r in rows]}


# -- email delivery ----------------------------------------------------------
@router.get("/email")
def email_status(_: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(EmailLog).order_by(EmailLog.id.desc()).limit(20))
    return {"configured": mailer.configured(),
            "recent": [{"id": r.id, "at": iso_local(r.at), "recipient": r.recipient, "subject": r.subject,
                        "status": r.status, "error": r.error} for r in rows]}


@router.post("/email/test")
def email_test(request: Request, actor: User = Depends(require_admin)) -> dict:
    request.app.state.limiter.check(f"email-test:{actor.id}", 3, 300)
    if not mailer.configured():
        raise AppError(409, "EMAIL_NOT_CONFIGURED", "Add BREVO_API_KEY and EMAIL_FROM to .env and restart.")
    request.app.state.mailer.send(actor.email, actor.person.name, "CampusPresence test email",
                                  mailer.render("Email is working", ["This is a test from your CampusPresence server."]),
                                  "test")
    return {"message": f"Test email queued for {actor.email}."}
