"""Leave requests and approvals."""

from __future__ import annotations

from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.college_schemas import LeaveDecisionIn, LeaveIn
from api.security import client_ip, current_user, get_db, require_admin, require_roles
from app.college import notify, reports
from app.college.core import AppError, audit, iso_local, now_local
from app.college.models import (
    ADMIN,
    LEAVE_APPROVED,
    LEAVE_CANCELLED,
    LEAVE_PENDING,
    LEAVE_REJECTED,
    MEMBER_ROLES,
    LeaveRequest,
    User,
)

router = APIRouter(prefix="/api/leaves", tags=["leaves"])


def _serialize(db: Session, rows: list[LeaveRequest]) -> list[dict]:
    users = {u.id: u for u in reports.members(db)}
    departments = reports.department_names(db)
    return [{"id": r.id, "leave_type": r.leave_type, "from": r.start_date.isoformat(), "to": r.end_date.isoformat(),
             "days": (r.end_date - r.start_date).days + 1, "reason": r.reason, "status": r.status,
             "created_at": iso_local(r.created_at), "decision_note": r.decision_note,
             **(reports.who(users[r.user_id], departments) if r.user_id in users else {})} for r in rows]


@router.get("")
def index(status: Optional[str] = None, user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    query = select(LeaveRequest).order_by(LeaveRequest.id.desc()).limit(500)
    if user.role != ADMIN:
        query = query.where(LeaveRequest.user_id == user.id)
    if status:
        query = query.where(LeaveRequest.status == status)
    return _serialize(db, list(db.scalars(query)))


@router.post("", status_code=201)
def apply(body: LeaveIn, request: Request, user: User = Depends(require_roles(*MEMBER_ROLES)),
          db: Session = Depends(get_db)) -> dict:
    request.app.state.limiter.check(f"leave:{user.id}", 10, 3600)
    today = now_local().date()
    if body.to < body.from_:
        raise AppError(422, "INVALID_RANGE", "The end date is before the start date.")
    if (body.to - body.from_).days >= 60 or body.from_ < today - timedelta(days=30) or body.to > today + timedelta(days=365):
        raise AppError(422, "INVALID_RANGE", "Choose up to 60 days, from the last month to a year ahead.")
    reason = body.reason.strip()
    if len(reason) < 5:
        raise AppError(422, "REASON_REQUIRED", "Give a reason of at least 5 characters.")
    clash = db.scalar(select(LeaveRequest.id).where(
        LeaveRequest.user_id == user.id, LeaveRequest.status.in_([LEAVE_PENDING, LEAVE_APPROVED]),
        LeaveRequest.start_date <= body.to, LeaveRequest.end_date >= body.from_).limit(1))
    if clash:
        raise AppError(409, "OVERLAP", "You already have a request covering some of these days.")
    leave = LeaveRequest(user_id=user.id, leave_type=body.leave_type, start_date=body.from_, end_date=body.to,
                         reason=reason, status=LEAVE_PENDING, created_at=now_local(), decision_note="")
    db.add(leave)
    db.commit()
    notify.leave_requested(request.app.state.mailer, db, user, leave)
    request.app.state.notifier.leave_requested(db, user, leave)
    return _serialize(db, [leave])[0]


@router.post("/{leave_id}/decision")
def decide(leave_id: int, body: LeaveDecisionIn, request: Request, actor: User = Depends(require_admin),
           db: Session = Depends(get_db)) -> dict:
    leave = db.get(LeaveRequest, leave_id)
    if leave is None:
        raise AppError(404, "NOT_FOUND", "No such leave request.")
    if leave.status != LEAVE_PENDING:
        raise AppError(409, "ALREADY_DECIDED", "This request has already been handled.")
    leave.status = LEAVE_APPROVED if body.approve else LEAVE_REJECTED
    leave.decided_at, leave.decided_by, leave.decision_note = now_local(), actor.id, body.note.strip()
    audit(db, actor, "leave.decide", "leave", leave.id, new={"status": leave.status, "note": leave.decision_note},
          ip=client_ip(request))
    db.commit()
    notify.leave_decided(request.app.state.mailer, db.get(User, leave.user_id), leave)
    request.app.state.notifier.leave_decided(leave)
    return _serialize(db, [leave])[0]


@router.post("/{leave_id}/cancel")
def cancel(leave_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    leave = db.get(LeaveRequest, leave_id)
    if leave is None or leave.user_id != user.id:
        raise AppError(404, "NOT_FOUND", "No such leave request.")
    if leave.status != LEAVE_PENDING:
        raise AppError(409, "ALREADY_DECIDED", "Only a pending request can be cancelled.")
    leave.status = LEAVE_CANCELLED
    db.commit()
    return _serialize(db, [leave])[0]
