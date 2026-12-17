"""Read-side queries shared by the admin list, reports, history and dashboards."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.college.attendance import (
    ATTENDED,
    Calendar,
    days_between,
    records_between,
    serialize_record,
    summarize,
)
from app.college.core import AppError, iso_local
from app.college.models import (
    ABSENT,
    FACULTY,
    LATE,
    MEMBER_ROLES,
    STAFF,
    STUDENT,
    AttendanceAttempt,
    Department,
    User,
)

MAX_RANGE_DAYS = 366


def check_range(start: date, end: date) -> None:
    if end < start:
        raise AppError(422, "INVALID_RANGE", "The end date is before the start date.")
    if (end - start).days >= MAX_RANGE_DAYS:
        raise AppError(422, "RANGE_TOO_LARGE", "Choose a range of one year or less.")


def members(db: Session, role: Optional[str] = None, department_id: Optional[int] = None,
            user_id: Optional[int] = None, code: Optional[str] = None, active_only: bool = False) -> list[User]:
    query = select(User).where(User.role.in_([role] if role else MEMBER_ROLES), User.role.in_(MEMBER_ROLES))
    if user_id:
        query = query.where(User.id == user_id)
    if active_only:
        query = query.where(User.is_active.is_(True))
    users = db.scalars(query).unique().all()
    if department_id:
        users = [u for u in users if u.profile and u.profile.department_id == department_id]
    if code:
        needle = code.strip().lower()
        users = [u for u in users if needle in u.person.person_code.lower() or needle in u.person.name.lower()]
    return sorted(users, key=lambda u: (u.person.name.lower(), u.id))


def who(user: User, departments: dict[int, str]) -> dict[str, Any]:
    profile = user.profile
    return {"user_id": user.id, "code": user.person.person_code, "name": user.person.name, "role": user.role,
            "department": departments.get(profile.department_id) if profile else None}


def department_names(db: Session) -> dict[int, str]:
    return {d.id: d.name for d in db.scalars(select(Department))}


def day_rows(db: Session, users: list[User], start: date, end: date,
             status: Optional[str] = None) -> list[dict[str, Any]]:
    """One row per user per day that has a record or counts as an absence."""
    check_range(start, end)
    calendar = Calendar(db)
    departments = department_names(db)
    records = records_between(db, start, end, [u.id for u in users])
    rows = []
    for day in reversed(list(days_between(start, min(end, calendar.now.date())))):
        for user in users:
            record = records.get((user.id, day))
            current = calendar.status(user, day, record)
            if record is None and current != ABSENT:
                continue
            if status and current != status:
                continue
            base = serialize_record(record) if record else {"id": None, "date": day.isoformat(), "status": ABSENT}
            rows.append({**base, **who(user, departments)})
    return rows


def percentages(db: Session, users: list[User], start: date, end: date) -> list[dict[str, Any]]:
    check_range(start, end)
    calendar = Calendar(db)
    departments = department_names(db)
    records = records_between(db, start, end, [u.id for u in users])
    return [{**who(u, departments), **summarize(calendar, u, start, end, records)} for u in users]


def department_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    totals: dict[str, dict[str, Any]] = {}
    for row in rows:
        entry = totals.setdefault(row["department"] or "Unassigned",
                                  {"department": row["department"] or "Unassigned", "members": 0,
                                   "working_days": 0, "present_days": 0, "absent_days": 0, "late_days": 0, "leave_days": 0})
        entry["members"] += 1
        for key in ("working_days", "present_days", "absent_days", "late_days", "leave_days"):
            entry[key] += row[key]
    for entry in totals.values():
        total = entry["working_days"]
        entry["percentage"] = round(100 * entry["present_days"] / total, 1) if total else None
    return sorted(totals.values(), key=lambda e: e["department"])


def rejected_rows(db: Session, users: list[User], start: date, end: date) -> list[dict[str, Any]]:
    check_range(start, end)
    by_id = {u.id: u for u in users}
    departments = department_names(db)
    query = (select(AttendanceAttempt)
             .where(AttendanceAttempt.accepted.is_(False), AttendanceAttempt.attempted_at >= start,
                    AttendanceAttempt.attempted_at < end + timedelta(days=1))
             .order_by(AttendanceAttempt.id.desc()))
    return [{"id": a.id, "attempted_at": iso_local(a.attempted_at), "code_reason": a.code,
             "distance_m": a.distance_m, "gps_accuracy_m": a.gps_accuracy_m, "similarity": a.similarity,
             "latitude": a.latitude, "longitude": a.longitude, "flags": a.flags, "ip": a.ip_address,
             **who(by_id[a.user_id], departments)}
            for a in db.scalars(query) if a.user_id in by_id]


def own_history(db: Session, user: User, start: date, end: date) -> dict[str, Any]:
    check_range(start, end)
    calendar = Calendar(db)
    records = records_between(db, start, end, [user.id])
    days = []
    for day in days_between(start, end):
        record = records.get((user.id, day))
        days.append({"date": day.isoformat(), "status": calendar.status(user, day, record),
                     "holiday": calendar.holidays.get(day),
                     "record": serialize_record(record) if record else None})
    return {"summary": summarize(calendar, user, start, end, records), "days": days}


def _rate(present: int, total: int) -> Optional[float]:
    return round(100 * present / total, 1) if total else None


def admin_dashboard(db: Session) -> dict[str, Any]:
    calendar = Calendar(db)
    today = calendar.now.date()
    users = members(db)
    active = [u for u in users if u.is_active]
    departments = department_names(db)
    first_of_month = today.replace(day=1)
    month_index = today.year * 12 + today.month - 1
    six_months = [date((month_index - i) // 12, (month_index - i) % 12 + 1, 1) for i in range(5, -1, -1)]
    start = min(six_months[0], today - timedelta(days=60))
    records = records_between(db, start, today)

    # (day, user) -> attended / counted, the basis of every chart below.
    # Today joins the trends only after closing time; until then the people who
    # have not marked yet are unknown, and counting only check-ins reads as 100%.
    settled = today if calendar.now.time() > calendar.closes else today - timedelta(days=1)
    daily: dict[date, dict[str, list[int]]] = {}
    for day in days_between(start, settled):
        if not calendar.is_working(day):
            continue
        tally = {role: [0, 0] for role in MEMBER_ROLES}
        for user in users:
            state = calendar.status(user, day, records.get((user.id, day)))
            if state in ("NONE", "PENDING", "LEAVE"):
                continue
            tally[user.role][1] += 1
            tally[user.role][0] += state in ATTENDED
        daily[day] = tally

    def combine(days: list[date]) -> dict[str, Any]:
        sums = {role: [0, 0] for role in MEMBER_ROLES}
        for day in days:
            for role, (present, total) in daily.get(day, {}).items():
                sums[role][0] += present
                sums[role][1] += total
        present = sum(v[0] for v in sums.values())
        total = sum(v[1] for v in sums.values())
        employees = [sums[FACULTY][0] + sums[STAFF][0], sums[FACULTY][1] + sums[STAFF][1]]
        return {"present": present, "absent": total - present, "rate": _rate(present, total),
                "students": _rate(*sums[STUDENT]), "faculty": _rate(*sums[FACULTY]),
                "staff": _rate(*sums[STAFF]), "employees": _rate(*employees)}

    today_counts = {}
    for role in MEMBER_ROLES:
        group = [u for u in active if u.role == role]
        present = sum(1 for u in group if (r := records.get((u.id, today))) and r.status in ATTENDED)
        expected = len(group) if calendar.is_working(today) else 0
        today_counts[role] = {"total": len(group), "present": present,
                              "absent_or_pending": max(expected - present, 0)}
    active_ids = {u.id for u in active}
    late_today = sum(1 for (uid, day), r in records.items() if day == today and uid in active_ids and r.status == LATE)

    month_days = [d for d in daily if d >= first_of_month]
    by_department = []
    for department_id, name in sorted(departments.items(), key=lambda kv: kv[1]):
        group = [u for u in users if u.profile and u.profile.department_id == department_id]
        if not group:
            continue
        rows = [summarize(calendar, u, first_of_month, settled, records) for u in group]
        present_now = sum(1 for u in group
                          if u.is_active and (r := records.get((u.id, today))) and r.status in ATTENDED)
        by_department.append({"department": name, "members": len(group), "present_today": present_now,
                              "rate": _rate(sum(r["present_days"] for r in rows),
                                            sum(r["working_days"] for r in rows))})

    recent = sorted((r for r in records.values() if r.check_in_at), key=lambda r: r.check_in_at, reverse=True)[:8]
    by_id = {u.id: u for u in users}

    weeks = []
    monday = today - timedelta(days=today.weekday())
    for i in range(7, -1, -1):
        first = monday - timedelta(weeks=i)
        weeks.append({"label": first.strftime("%d %b"), **combine(list(days_between(first, first + timedelta(days=6))))})

    return {
        "date": today.isoformat(),
        "is_working_day": calendar.is_working(today),
        "today": today_counts,
        "late_today": late_today,
        "overall_rate": combine(month_days)["rate"],
        "departments": by_department,
        "daily": [{"label": d.strftime("%d %b"), **combine([d])} for d in sorted(daily)[-14:]],
        "weekly": weeks,
        "monthly": [{"label": m.strftime("%b %Y"), **combine([d for d in daily if (d.year, d.month) == (m.year, m.month)])}
                    for m in six_months],
        "recent": [{**serialize_record(r), **who(by_id[r.user_id], departments)} for r in recent if r.user_id in by_id],
    }
