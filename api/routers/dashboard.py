"""Role-specific dashboard data."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from api.security import get_db, require_admin, require_roles
from app.college import attendance, reports
from app.college.core import now_local
from app.college.models import FACULTY, STAFF, STUDENT, User

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/admin")
def admin(_: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    return reports.admin_dashboard(db)


def _member_dashboard(db: Session, user: User) -> dict:
    today = now_local().date()
    start, end = attendance.month_bounds(None)
    month = reports.own_history(db, user, start, end)
    year = attendance.Calendar(db).year_start or user.created_at.date()
    overall = reports.own_history(db, user, max(year, today - timedelta(days=364)), today)
    checked_in = [d["record"] for d in overall["days"] if d["record"] and d["record"]["check_in_at"]]
    todays = next(d for d in month["days"] if d["date"] == today.isoformat())
    rules = attendance.get_settings(db)
    return {
        "today": todays, "month": month, "overall": overall["summary"],
        "last_check_in": checked_in[-1]["check_in_at"] if checked_in else None,
        "recent": list(reversed(checked_in[-6:])),
        "hours": {"opens_at": rules.opens_at, "late_after": rules.late_after, "closes_at": rules.closes_at},
    }


@router.get("/student")
def student(user: User = Depends(require_roles(STUDENT)), db: Session = Depends(get_db)) -> dict:
    return _member_dashboard(db, user)


@router.get("/employee")
def employee(user: User = Depends(require_roles(FACULTY, STAFF)), db: Session = Depends(get_db)) -> dict:
    return _member_dashboard(db, user)
