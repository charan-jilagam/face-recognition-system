#!/usr/bin/env python
"""Fill the database with made-up demo people, attendance and leave requests.

    python scripts/seed_demo.py                 # adds demo data
    python scripts/seed_demo.py --password "Another-Pass-1"
    python scripts/seed_demo.py --remove        # deletes only what this script added

Everything is fictional: no face images, no real names or emails (example.edu).
Demo members have no enrolled face, so they appear in lists and reports but
cannot check in by camera until a face is enrolled. All demo accounts share one
password and use the IDs DEMO-A01, DEMO-F01, DEMO-S01 ... Remove them before
real use. Running it twice does nothing the second time.
"""

from __future__ import annotations

import argparse
import random
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.college.envfile import load_env_file  # noqa: E402

load_env_file()

from sqlalchemy import delete, select  # noqa: E402

from app import config  # noqa: E402
from app.college.attendance import get_location, get_settings  # noqa: E402
from app.college.core import AppError, check_password_strength, now_local  # noqa: E402
from app.college.database import database_url, make_engine, make_session_factory, run_migrations  # noqa: E402
from app.college.models import (  # noqa: E402
    ABSENT, ADMIN, FACULTY, LATE, PRESENT, STAFF, STUDENT, AcademicYear, Attendance, Department, Holiday,
    LeaveRequest, LocationPing, Notification, Person, User,
)
from app.college.people import create_account  # noqa: E402

PREFIX = "DEMO-"
# Sample campus point (Gachibowli, Hyderabad). Change it under Location & Geofence.
LAT, LON = 17.4455, 78.3489

DEPARTMENTS = [("CSE", "Computer Science"), ("ECE", "Electronics"), ("MECH", "Mechanical"), ("ADM", "Administration")]
FACULTY_NAMES = ["Dr. Meera Nair", "Prof. Arjun Reddy", "Dr. Kavita Sharma", "Prof. Rohan Iyer"]
STAFF_NAMES = ["Suresh Kumar", "Lakshmi Devi", "Imran Khan"]
STUDENT_NAMES = [
    "Aarav Patel", "Diya Menon", "Kabir Singh", "Ananya Rao", "Vihaan Gupta", "Ishita Joshi", "Rahul Verma",
    "Sneha Pillai", "Aditya Bose", "Nisha Kapoor", "Karthik Naidu", "Pooja Hegde", "Manav Shah", "Tanvi Desai",
    "Harsh Vardhan", "Riya Chatterjee", "Yash Malhotra", "Sana Sheikh",
]


def build(db, password: str) -> None:
    rnd = random.Random(2026)
    today = now_local().date()
    if db.scalar(select(Person.id).where(Person.person_code.like(f"{PREFIX}%"))):
        print("Demo data is already there. Use --remove first to rebuild it.")
        return

    departments = {}
    for code, name in DEPARTMENTS:
        row = db.scalar(select(Department).where(Department.code == code)) or Department(code=code, name=name)
        db.add(row)
        departments[code] = row
    year = db.scalar(select(AcademicYear).where(AcademicYear.is_current.is_(True)))
    if year is None:
        start = date(today.year if today.month >= 6 else today.year - 1, 6, 1)
        year = AcademicYear(name=f"{start.year}-{str(start.year + 1)[2:]}", start_date=start,
                            end_date=date(start.year + 1, 5, 31), is_current=True)
        db.add(year)
    db.flush()

    location = get_location(db)
    if location.latitude is None:
        location.name, location.address = "Sample Institute of Technology", "Gachibowli, Hyderabad"
        location.latitude, location.longitude, location.radius_m = LAT, LON, 200.0
    get_settings(db)

    for offset, name in ((9, "Founders' Day"), (17, "Staff development day")):
        day = today - timedelta(days=offset)
        if day.weekday() != 6 and db.get(Holiday, day) is None:
            db.add(Holiday(day=day, name=name))

    members: list[User] = []
    admin = create_account(db, None, ADMIN, {"code": f"{PREFIX}A01", "name": "Demo Administrator",
                                             "email": "demo.admin@example.edu"}, password)
    people = [(FACULTY, f"{PREFIX}F{i:02d}", n, "Assistant Professor" if i % 2 else "Professor",
               list(departments)[(i - 1) % 3]) for i, n in enumerate(FACULTY_NAMES, 1)]
    people += [(STAFF, f"{PREFIX}T{i:02d}", n, ["Office Assistant", "Lab Technician", "Librarian"][i - 1], "ADM")
               for i, n in enumerate(STAFF_NAMES, 1)]
    people += [(STUDENT, f"{PREFIX}S{i:02d}", n, "", list(departments)[(i - 1) % 3])
               for i, n in enumerate(STUDENT_NAMES, 1)]
    for index, (role, code, name, designation, dept) in enumerate(people, 1):
        data = {"code": code, "name": name, "email": f"{code.lower()}@example.edu", "phone": f"90000{index:05d}",
                "department_id": departments[dept].id, "joining_date": date(today.year - 1, 6, 15)}
        if role == STUDENT:
            data.update(roll_number=f"R{today.year % 100}{index:03d}", course="B.Tech", year=(index % 4) + 1,
                        section="AB"[index % 2], academic_year_id=year.id)
        else:
            data["designation"] = designation
        user = create_account(db, admin, role, data, password)
        user.must_change_password = False
        user.consent_at = now_local()
        user.created_at = now_local() - timedelta(days=40)  # absences are counted from this day
        members.append(user)
    admin.must_change_password = False
    db.flush()

    # Thirty days of attendance. Each member has their own habits.
    settings = get_settings(db)
    off = {int(d) for d in settings.weekly_off.split(",") if d.strip()}
    holidays = {h.day for h in db.scalars(select(Holiday))}
    leave_days: dict[int, set[date]] = {}
    sick = [m for m in members if m.role == STUDENT][:4]
    for k, member in enumerate(sick):
        start = today - timedelta(days=5 + k * 3)
        leave_days[member.id] = {start, start + timedelta(days=1)}
        db.add(LeaveRequest(user_id=member.id, leave_type="SICK", start_date=start, end_date=start + timedelta(days=1),
                            reason="Fever, doctor's advice to rest", status="APPROVED",
                            created_at=datetime.combine(start, time(8, 5)) - timedelta(days=1),
                            decided_at=datetime.combine(start, time(9, 0)) - timedelta(days=1),
                            decided_by=admin.id, decision_note="Get well soon"))
    for member, kind, days_ahead, status in ((members[0], "CASUAL", 3, "PENDING"), (members[5], "ON_DUTY", 2, "PENDING"),
                                             (members[8], "CASUAL", 4, "PENDING"), (members[10], "OTHER", 1, "REJECTED")):
        start = today + timedelta(days=days_ahead)
        db.add(LeaveRequest(user_id=member.id, leave_type=kind, start_date=start, end_date=start,
                            reason="Family function" if kind != "ON_DUTY" else "Inter-college workshop",
                            status=status, created_at=now_local() - timedelta(hours=rnd.randint(2, 30)),
                            decided_at=now_local() - timedelta(hours=1) if status == "REJECTED" else None,
                            decided_by=admin.id if status == "REJECTED" else None,
                            decision_note="Exams that week" if status == "REJECTED" else ""))

    for member in members:
        punctual = rnd.uniform(0.7, 0.97)
        for back in range(30, -1, -1):
            day = today - timedelta(days=back)
            if day.weekday() in off or day in holidays or day in leave_days.get(member.id, ()):
                continue
            if day == today and now_local().time() < time(9, 30):
                continue
            if rnd.random() > 0.93:  # absent: no record, shown as absent
                continue
            late = rnd.random() > punctual
            check_in = datetime.combine(day, time(9, rnd.randint(20, 55)) if late else time(8, rnd.randint(30, 59)))
            out = day != today
            outside = rnd.random() < 0.05
            record = Attendance(
                user_id=member.id, attendance_date=day, check_in_at=check_in,
                check_out_at=datetime.combine(day, time(rnd.randint(16, 17), rnd.randint(0, 59))) if out else None,
                latitude=LAT + (0.02 if outside else rnd.uniform(-0.0007, 0.0007)),
                longitude=LON + (0.02 if outside else rnd.uniform(-0.0007, 0.0007)),
                gps_accuracy_m=round(rnd.uniform(6, 30), 1), distance_m=round(rnd.uniform(15, 150) if not outside else 2400, 1),
                similarity=round(rnd.uniform(0.62, 0.9), 3), face_verified=True, location_verified=not outside,
                outside_campus=outside, status=LATE if late else PRESENT, method="FACE", created_at=check_in,
            )
            db.add(record)
            db.flush()
            if member.role != STUDENT and out:
                for step in range(5):
                    at = check_in + timedelta(minutes=110 * (step + 1))
                    db.add(LocationPing(attendance_id=record.id, at=at, latitude=LAT + rnd.uniform(-0.0006, 0.0006),
                                        longitude=LON + rnd.uniform(-0.0006, 0.0006), accuracy_m=12.0,
                                        distance_m=round(rnd.uniform(20, 140), 1), inside=True))
    for member in members[:3]:
        db.add(Notification(user_id=admin.id, at=now_local() - timedelta(minutes=rnd.randint(5, 90)),
                            title="Leave request", body=f"{member.person.name} applied for leave.", url="/admin/leaves"))
    db.commit()
    print(f"Added {len(members)} members and 31 days of attendance.")
    print(f"Sign in with DEMO-A01 (admin), DEMO-F01 (faculty), DEMO-T01 (staff) or DEMO-S01 (student).")


def remove(db) -> None:
    ids = list(db.scalars(select(User.id).join(Person).where(Person.person_code.like(f"{PREFIX}%"))))
    if not ids:
        print("No demo data found.")
        return
    attendance = select(Attendance.id).where(Attendance.user_id.in_(ids))
    db.execute(delete(LocationPing).where(LocationPing.attendance_id.in_(attendance)))
    db.execute(delete(Attendance).where(Attendance.user_id.in_(ids)))
    db.execute(delete(LeaveRequest).where(LeaveRequest.user_id.in_(ids)))
    db.execute(delete(Notification).where(Notification.user_id.in_(ids)))
    for user in db.scalars(select(User).where(User.id.in_(ids))):
        person = user.person
        db.delete(user)
        db.flush()
        db.delete(person)
    db.commit()
    print(f"Removed {len(ids)} demo accounts and their records.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--password", default="Demo@12345", help="shared password for every demo account")
    parser.add_argument("--remove", action="store_true", help="delete the demo accounts and their records")
    args = parser.parse_args()
    config.ensure_directories()
    run_migrations()
    with make_session_factory(make_engine(database_url()))() as db:
        try:
            if args.remove:
                remove(db)
            else:
                check_password_strength(args.password)
                build(db, args.password)
        except AppError as exc:
            db.rollback()
            print(f"ERROR: {exc.message}")
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
