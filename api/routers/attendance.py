"""Marking, history, administration, corrections and reports."""

from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from api.college_schemas import ConsentIn, CorrectionIn, ManualIn, PingIn, Status
from api.routers.face import read_image
from api.routers.people import csv_response
from api.security import client_ip, current_user, get_db, get_faces, require_admin, require_roles
from app.college import attendance, notify, reports
from app.college.core import AppError, audit, now_local
from app.college.face import FaceService
from app.college.models import ADMIN, FACULTY, MEMBER_ROLES, STAFF, STUDENT, Attendance, LocationPing, User
from app.college.people import get_member

router = APIRouter(prefix="/api/attendance", tags=["attendance"])
require_member = require_roles(*MEMBER_ROLES)
require_employee = require_roles(FACULTY, STAFF)
require_reviewer = require_roles(ADMIN, FACULTY)

DAY_COLUMNS = ["date", "code", "name", "role", "department", "status", "check_in_at", "check_out_at",
               "worked_minutes", "method",
               "distance_m", "gps_accuracy_m", "similarity", "outside_campus"]
SUMMARY_COLUMNS = ["code", "name", "role", "department", "working_days", "present_days", "absent_days",
                   "late_days", "leave_days", "percentage"]
DEPARTMENT_COLUMNS = ["department", "members", "working_days", "present_days", "absent_days", "late_days",
                      "percentage"]
REJECTED_COLUMNS = ["attempted_at", "code", "name", "role", "department", "code_reason", "distance_m",
                    "gps_accuracy_m", "similarity", "flags"]


def _page(rows: list, page: int, page_size: int) -> dict:
    start = (page - 1) * page_size
    return {"items": rows[start:start + page_size], "total": len(rows), "page": page, "page_size": page_size}


def _csv(name: str, columns: list[str], rows: list[dict]) -> Response:
    return csv_response(name, columns, [[row.get(c) for c in columns] for row in rows])


@router.post("/mark", status_code=201)
def mark(request: Request, file: UploadFile = File(..., description="Live camera frame"),
               latitude: Optional[float] = Form(None, ge=-90, le=90),
               longitude: Optional[float] = Form(None, ge=-180, le=180),
               accuracy: Optional[float] = Form(None, ge=0),
               user: User = Depends(require_member), db: Session = Depends(get_db),
               faces: FaceService = Depends(get_faces)) -> dict:
    """The server decides identity, location, time and status; the client sends only evidence."""
    request.app.state.limiter.check(f"attendance:{user.id}", 10)
    record = attendance.mark_attendance(db, faces, user, read_image(file), latitude, longitude,
                                        accuracy, ip=client_ip(request))
    notify.attendance_email(request.app.state.mailer, user, record, "checkin")
    request.app.state.notifier.attendance(db, user, record, "checkin")
    return attendance.serialize_record(record)


@router.post("/checkout")
def checkout(request: Request, file: UploadFile = File(..., description="Live camera frame"),
             latitude: Optional[float] = Form(None, ge=-90, le=90),
             longitude: Optional[float] = Form(None, ge=-180, le=180),
             accuracy: Optional[float] = Form(None, ge=0),
             user: User = Depends(require_member), db: Session = Depends(get_db),
             faces: FaceService = Depends(get_faces)) -> dict:
    request.app.state.limiter.check(f"attendance:{user.id}", 10)
    record = attendance.check_out(db, faces, user, read_image(file), latitude, longitude, accuracy,
                                  ip=client_ip(request))
    notify.attendance_email(request.app.state.mailer, user, record, "checkout")
    request.app.state.notifier.attendance(db, user, record, "checkout")
    return attendance.serialize_record(record)


@router.post("/location-consent")
def location_consent(body: ConsentIn, request: Request, user: User = Depends(require_employee),
                     db: Session = Depends(get_db)) -> dict:
    user.location_consent_at = now_local() if body.consent else None
    audit(db, user, "location.consent", "user", user.id, new={"consent": body.consent}, ip=client_ip(request))
    db.commit()
    return {"consented": body.consent}


@router.post("/ping")
def ping(body: PingIn, request: Request, user: User = Depends(require_employee), db: Session = Depends(get_db)) -> dict:
    request.app.state.limiter.check(f"ping:{user.id}", 20)
    return {"stored": attendance.add_ping(db, user, body.latitude, body.longitude, body.accuracy)}


@router.get("/live")
def live(_: User = Depends(require_admin), db: Session = Depends(get_db)) -> list[dict]:
    """Employees who are checked in and not yet checked out."""
    departments = reports.department_names(db)
    users = {u.id: u for u in reports.members(db) if u.role in (FACULTY, STAFF)}
    rows = db.scalars(select(Attendance).where(
        Attendance.attendance_date == now_local().date(), Attendance.check_in_at.is_not(None),
        Attendance.check_out_at.is_(None), Attendance.user_id.in_(users)))
    result = []
    for record in rows:
        last = db.scalar(select(LocationPing).where(LocationPing.attendance_id == record.id)
                         .order_by(LocationPing.id.desc()).limit(1))
        user = users[record.user_id]
        result.append({**reports.who(user, departments), "attendance_id": record.id,
                       "check_in_at": attendance.serialize_record(record)["check_in_at"],
                       "sharing": bool(user.location_consent_at),
                       "last": attendance.serialize_ping(last) if last else None})
    return result


@router.get("/outside")
def outside(start: Optional[date] = Query(None, alias="from"), end: Optional[date] = Query(None, alias="to"),
            viewer: User = Depends(require_reviewer), db: Session = Depends(get_db)) -> list[dict]:
    """Attendance taken off campus. Faculty see students of their own department only."""
    start = start or now_local().date()
    end = end or start
    if viewer.role == ADMIN:
        users = reports.members(db)
    elif viewer.profile is None or viewer.profile.department_id is None:
        users = []
    else:
        users = reports.members(db, STUDENT, viewer.profile.department_id)
    by_id = {u.id: u for u in users}
    departments = reports.department_names(db)
    rows = db.scalars(select(Attendance).where(
        Attendance.attendance_date.between(start, end), Attendance.user_id.in_(by_id),
        or_(Attendance.outside_campus.is_(True), Attendance.check_out_outside.is_(True)))
        .order_by(Attendance.attendance_date.desc(), Attendance.check_in_at.desc()))
    result = []
    for record in rows:
        row = {**reports.who(by_id[record.user_id], departments), **attendance.serialize_record(record)}
        if viewer.role == ADMIN:  # exact coordinates stay with the administrator
            row["position"] = ([record.latitude, record.longitude] if record.outside_campus
                               else [record.check_out_latitude, record.check_out_longitude])
        else:
            for key in ("latitude", "longitude", "similarity"):
                row.pop(key, None)
        result.append(row)
    return result


@router.get("/today")
def today(user: User = Depends(require_member), db: Session = Depends(get_db)) -> dict:
    day = now_local().date()
    record = attendance.today_record(db, user)
    rules = attendance.get_settings(db)
    tracked = user.role in (FACULTY, STAFF) and rules.track_employee_location
    return {"date": day.isoformat(), "status": attendance.Calendar(db).status(user, day, record),
            "record": attendance.serialize_record(record) if record else None,
            "opens_at": rules.opens_at, "late_after": rules.late_after, "closes_at": rules.closes_at,
            "tracking": {"enabled": tracked, "consented": bool(user.location_consent_at),
                         "active": bool(tracked and record and record.check_in_at and not record.check_out_at)}}


def _subject(db: Session, viewer: User, user_id: Optional[int]) -> User:
    """Members may only read themselves; admins may name any member."""
    if viewer.role != ADMIN:
        if user_id not in (None, viewer.id):
            raise AppError(403, "FORBIDDEN", "You can only view your own attendance.")
        return viewer
    if user_id is None:
        raise AppError(422, "USER_REQUIRED", "Choose whose history to view.")
    return get_member(db, user_id)


@router.get("/history", response_model=None)
def history(month: Optional[str] = None, user_id: Optional[int] = None,
            start: Optional[date] = Query(None, alias="from"), end: Optional[date] = Query(None, alias="to"),
            format: Literal["json", "csv"] = "json",
            viewer: User = Depends(current_user), db: Session = Depends(get_db)):
    subject = _subject(db, viewer, user_id)
    if not (start and end):
        start, end = attendance.month_bounds(month)
    data = reports.own_history(db, subject, start, end)
    if format == "csv":
        rows = [[d["date"], d["status"], *[(d["record"] or {}).get(key) for key in
                 ("check_in_at", "check_out_at", "worked_minutes", "method")]] for d in data["days"] if d["status"] not in ("UPCOMING", "NONE")]
        return csv_response(f"attendance-{subject.person.person_code}-{start}-{end}.csv",
                            ["date", "status", "check_in_at", "check_out_at", "worked_minutes", "method"], rows)
    return data


@router.get("")
def index(start: Optional[date] = Query(None, alias="from"), end: Optional[date] = Query(None, alias="to"),
          role: Optional[str] = None, department_id: Optional[int] = None, q: str = "",
          status: Optional[Status] = None, user_id: Optional[int] = None,
          page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
          _: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    start = start or now_local().date()
    users = reports.members(db, role, department_id, user_id, q)
    return _page(reports.day_rows(db, users, start, end or start, status), page, page_size)


@router.get("/reports", response_model=None)
def report(start: date = Query(alias="from"), end: date = Query(alias="to"),
           type: Literal["detail", "summary", "department", "absent", "late", "rejected"] = "summary",
           role: Optional[str] = None, department_id: Optional[int] = None, user_id: Optional[int] = None,
           q: str = "", format: Literal["json", "csv"] = "json",
           _: User = Depends(require_admin), db: Session = Depends(get_db)):
    users = reports.members(db, role, department_id, user_id, q)
    if type == "summary":
        columns, rows = SUMMARY_COLUMNS, reports.percentages(db, users, start, end)
    elif type == "department":
        columns, rows = DEPARTMENT_COLUMNS, reports.department_rows(reports.percentages(db, users, start, end))
    elif type == "rejected":
        columns, rows = REJECTED_COLUMNS, reports.rejected_rows(db, users, start, end)
    else:
        status = {"absent": "ABSENT", "late": "LATE"}.get(type)
        columns, rows = DAY_COLUMNS, reports.day_rows(db, users, start, end, status)
    if format == "csv":
        return _csv(f"{type}-{start}-{end}.csv", columns, rows)
    return {"type": type, "from": start.isoformat(), "to": end.isoformat(), "columns": columns, "rows": rows[:5000],
            "total": len(rows)}


@router.post("/manual", status_code=201)
def manual(body: ManualIn, request: Request, actor: User = Depends(require_admin),
           db: Session = Depends(get_db)) -> dict:
    """Record a day that has no record yet (or override it), with a reason."""
    user = get_member(db, body.user_id)
    if user.role == ADMIN:
        raise AppError(422, "NOT_A_MEMBER", "Administrators do not have attendance.")
    record = attendance.apply_correction(db, actor, user, body.date, body.status, body.reason, client_ip(request),
                                         body.check_in, body.check_out)
    notify.attendance_email(request.app.state.mailer, user, record, "manual")
    request.app.state.notifier.attendance(db, user, record, "manual")
    return attendance.serialize_record(record)


def _record_for(db: Session, record_id: int, viewer: User) -> Attendance:
    record = db.get(Attendance, record_id)
    # Same answer for "missing" and "someone else's", so IDs cannot be probed.
    if record is None or (viewer.role != ADMIN and record.user_id != viewer.id):
        raise AppError(404, "NOT_FOUND", "No such attendance record.")
    return record


@router.get("/{record_id}")
def detail(record_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return attendance.serialize_record(_record_for(db, record_id, user))


@router.put("/{record_id}/correct")
def correct(record_id: int, body: CorrectionIn, request: Request, actor: User = Depends(require_admin),
            db: Session = Depends(get_db)) -> dict:
    record = _record_for(db, record_id, actor)
    user = get_member(db, record.user_id)
    updated = attendance.apply_correction(db, actor, user, record.attendance_date, body.status, body.reason,
                                          client_ip(request), body.check_in, body.check_out)
    notify.attendance_email(request.app.state.mailer, user, updated, "manual")
    request.app.state.notifier.attendance(db, user, updated, "manual")
    return attendance.serialize_record(updated)


@router.get("/{record_id}/trail")
def trail(record_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    record = _record_for(db, record_id, user)
    pings = db.scalars(select(LocationPing).where(LocationPing.attendance_id == record.id).order_by(LocationPing.id))
    return {"record": attendance.serialize_record(record), "points": [attendance.serialize_ping(p) for p in pings]}
