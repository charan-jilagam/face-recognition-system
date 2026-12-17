"""The messages the application sends."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.college.mailer import Mailer, render
from app.college.models import ADMIN, Attendance, LeaveRequest, User


def _time(value: Optional[datetime]) -> str:
    return value.strftime("%I:%M %p").lstrip("0") if value else "-"


def duration(start: Optional[datetime], end: Optional[datetime]) -> str:
    if not (start and end):
        return "-"
    hours, minutes = divmod(int((end - start).total_seconds() // 60), 60)
    return f"{hours}h {minutes:02d}m"


def attendance_email(mailer: Mailer, user: User, record: Attendance, event: str) -> None:
    """``event`` is "checkin", "checkout" or "manual"."""
    day = record.attendance_date.strftime("%d %b %Y")
    title = {"checkin": "Attendance marked", "checkout": "Checked out",
             "manual": "Attendance updated by the administrator"}[event]
    facts = [("Date", day), ("Status", record.status.title()), ("Login", _time(record.check_in_at))]
    if record.check_out_at:
        facts += [("Logout", _time(record.check_out_at)),
                  ("Total time", duration(record.check_in_at, record.check_out_at))]
    if record.outside_campus or record.check_out_outside:
        facts.append(("Location", "Recorded from outside campus. You can retake it today in the app."))
    content = render(title, [f"Hello {user.person.name},", f"Your attendance for {day} has been recorded."], facts)
    mailer.send(user.email, user.person.name, f"{title}: {day}", content, f"attendance.{event}")


def otp_email(mailer: Mailer, user: User, code: str) -> None:
    content = render("Your password reset code",
                     [f"Hello {user.person.name},", "Enter this code to set a new password. It expires in 10 minutes.",
                      "If you did not ask for it, you can ignore this email."], highlight=code)
    mailer.send(user.email, user.person.name, "Your CampusPresence code", content, "otp")


def _leave_facts(leave: LeaveRequest) -> list[tuple[str, str]]:
    return [("Type", leave.leave_type.title()), ("From", leave.start_date.strftime("%d %b %Y")),
            ("To", leave.end_date.strftime("%d %b %Y")), ("Reason", leave.reason)]


def leave_requested(mailer: Mailer, db: Session, user: User, leave: LeaveRequest) -> None:
    admins = db.scalars(select(User).where(User.role == ADMIN, User.is_active.is_(True))).unique()
    for admin in admins:
        content = render("Leave request waiting", [f"{user.person.name} ({user.person.person_code}) asked for leave."],
                         _leave_facts(leave))
        mailer.send(admin.email, admin.person.name, f"Leave request from {user.person.name}", content, "leave.request")


def leave_decided(mailer: Mailer, user: User, leave: LeaveRequest) -> None:
    word = leave.status.lower()
    facts = _leave_facts(leave) + ([("Note", leave.decision_note)] if leave.decision_note else [])
    content = render(f"Leave {word}", [f"Hello {user.person.name},", f"Your leave request was {word}."], facts)
    mailer.send(user.email, user.person.name, f"Your leave request was {word}", content, "leave.decision")
