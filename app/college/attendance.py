"""Attendance policy: marking, day status, working days and percentages."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any, Callable, Iterable, Optional

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.college.core import AppError, audit, haversine_m, iso_local, now_local, sha256_hex
from app.college.face import FaceService, decode_image
from app.college.models import (
    ABSENT,
    LATE,
    LEAVE,
    LEAVE_APPROVED,
    PRESENT,
    REJECTED,
    AcademicYear,
    Attendance,
    AttendanceAttempt,
    AttendanceSettings,
    CollegeLocation,
    Holiday,
    LeaveRequest,
    LocationPing,
    User,
)
from app import config

ATTENDED = (PRESENT, LATE)


def get_settings(db: Session) -> AttendanceSettings:
    row = db.get(AttendanceSettings, 1)
    if row is None:
        row = AttendanceSettings(id=1)
        db.add(row)
        db.commit()
    return row


def get_location(db: Session) -> CollegeLocation:
    row = db.get(CollegeLocation, 1)
    if row is None:
        row = CollegeLocation(id=1)
        db.add(row)
        db.commit()
    return row


def _clock(value: str) -> time:
    return datetime.strptime(value, "%H:%M").time()


def weekly_off(rules: AttendanceSettings) -> set[int]:
    return {int(v) for v in rules.weekly_off.split(",") if v != ""}


def threshold_for(rules: AttendanceSettings) -> float:
    return rules.similarity_threshold or config.RECOGNITION_THRESHOLD


def check_location(db: Session, latitude: Optional[float], longitude: Optional[float],
                   accuracy: Optional[float]) -> dict[str, Any]:
    """Server-side geofence decision for a reported position."""
    place, rules = get_location(db), get_settings(db)
    result: dict[str, Any] = {"required": place.is_enabled, "distance_m": None, "radius_m": place.radius_m,
                              "ok": True, "allowed": True, "code": "OK", "message": "Location verified."}
    has_position = latitude is not None and longitude is not None
    if has_position and place.latitude is not None:
        result["distance_m"] = round(haversine_m(latitude, longitude, place.latitude, place.longitude), 1)
    if not place.is_enabled:
        return result

    def fail(code: str, message: str) -> dict[str, Any]:
        # A position we have but cannot confirm as on campus may still be accepted, flagged.
        flaggable = code in ("OUTSIDE_GEOFENCE", "GPS_ACCURACY") and rules.allow_outside_campus
        result.update(ok=False, allowed=flaggable and has_position, code=code, message=message)
        return result

    if place.latitude is None or place.longitude is None:
        return fail("LOCATION_NOT_CONFIGURED", "The college location has not been configured yet.")
    if not has_position:
        return fail("LOCATION_DENIED", "Location permission denied or unavailable.")
    if accuracy is None or accuracy <= 0 or accuracy > rules.max_gps_accuracy_m:
        return fail("GPS_ACCURACY", f"GPS accuracy insufficient (needs {rules.max_gps_accuracy_m:.0f} m or better). "
                                    "Move near a window or outdoors and retry.")
    if result["distance_m"] > place.radius_m:
        return fail("OUTSIDE_GEOFENCE",
                    f"Outside college geofence: {result['distance_m']:.0f} m away, limit {place.radius_m:.0f} m.")
    return result


def _suspicion_flags(db: Session, user: User, now: datetime, lat: Optional[float], lon: Optional[float],
                     accuracy: Optional[float]) -> list[str]:
    flags = []
    if accuracy is not None and accuracy < 1:
        flags.append("implausible_accuracy")
    place = get_location(db)
    if lat is not None and place.latitude is not None:
        if round(lat, 6) == round(place.latitude, 6) and round(lon or 0, 6) == round(place.longitude, 6):
            flags.append("exact_college_coordinates")
        previous = db.scalar(
            select(AttendanceAttempt)
            .where(AttendanceAttempt.user_id == user.id, AttendanceAttempt.latitude.is_not(None))
            .order_by(AttendanceAttempt.id.desc())
            .limit(1)
        )
        if previous and lon is not None:
            metres = haversine_m(lat, lon, previous.latitude, previous.longitude)
            seconds = max((now - previous.attempted_at).total_seconds(), 1)
            if metres > 2000 and metres / seconds > 55:  # faster than ~200 km/h
                flags.append("impossible_travel")
    recent = db.scalar(
        select(func.count()).select_from(AttendanceAttempt).where(
            AttendanceAttempt.user_id == user.id,
            AttendanceAttempt.accepted.is_(False),
            AttendanceAttempt.attempted_at >= now - timedelta(minutes=10),
        )
    )
    if recent >= 4:
        flags.append("repeated_attempts")
    return flags


def _verify_evidence(
    db: Session,
    faces: FaceService,
    user: User,
    image_bytes: bytes,
    latitude: Optional[float],
    longitude: Optional[float],
    accuracy: Optional[float],
    ip: str,
    precondition: Callable[[datetime, AttendanceSettings], Optional[tuple[int, str, str]]],
) -> tuple[AttendanceAttempt, dict[str, Any]]:
    """Replay, geofence and face checks shared by check-in and check-out."""
    now = now_local()
    rules = get_settings(db)
    digest = sha256_hex(image_bytes)
    attempt = AttendanceAttempt(
        user_id=user.id, attempted_at=now, accepted=False, code="", latitude=latitude, longitude=longitude,
        gps_accuracy_m=accuracy, image_sha256=digest, ip_address=ip,
        flags=",".join(_suspicion_flags(db, user, now, latitude, longitude, accuracy)),
    )

    def reject(status: int, code: str, message: str) -> None:
        attempt.code = code
        db.add(attempt)
        db.commit()
        raise AppError(status, code, message,
                       {"distance_m": attempt.distance_m, "similarity": attempt.similarity})

    if not user.is_active:
        reject(403, "ACCOUNT_INACTIVE", "Account inactive.")
    problem = precondition(now, rules)
    if problem:
        reject(*problem)
    if db.scalar(select(AttendanceAttempt.id).where(AttendanceAttempt.image_sha256 == digest).limit(1)):
        reject(409, "REPLAYED_IMAGE", "This image was submitted before. Capture a new one.")

    location = check_location(db, latitude, longitude, accuracy)
    attempt.distance_m = location["distance_m"]
    if not location["allowed"]:
        reject(403, location["code"], location["message"])

    similarity, code, message = faces.verify(db, user, decode_image(image_bytes), threshold_for(rules))
    attempt.similarity = round(float(similarity), 4)
    if code != "OK":
        reject(422, code, message)
    attempt.accepted, attempt.code = True, "OK"
    return attempt, location


def today_record(db: Session, user: User) -> Optional[Attendance]:
    return db.scalar(select(Attendance).where(Attendance.user_id == user.id,
                                              Attendance.attendance_date == now_local().date()))


def mark_attendance(
    db: Session,
    faces: FaceService,
    user: User,
    image_bytes: bytes,
    latitude: Optional[float],
    longitude: Optional[float],
    accuracy: Optional[float],
    ip: str = "",
) -> Attendance:
    """Verify time window, location and face, then insert today's single record.

    Raises:
        AppError: with a specific rejection code. Every outcome is logged in
            ``attendance_attempts``.
    """

    def precondition(now: datetime, rules: AttendanceSettings):
        existing = today_record(db, user)
        if existing and not can_retake_check_in(existing):
            return 409, "ALREADY_MARKED", "Attendance is already marked for today."
        if not _clock(rules.opens_at) <= now.time() <= _clock(rules.closes_at):
            return 403, "OUTSIDE_HOURS", f"Attendance is open from {rules.opens_at} to {rules.closes_at}."
        return None

    attempt, location = _verify_evidence(db, faces, user, image_bytes, latitude, longitude, accuracy, ip,
                                         precondition)
    now, rules = attempt.attempted_at, get_settings(db)
    outside = not location["ok"]
    record = today_record(db, user)
    if record is None:
        record = Attendance(user_id=user.id, attendance_date=now.date(), created_at=now, retake_count=0)
        db.add(record)
    elif can_retake_check_in(record):
        record.retake_count += 1
    else:  # a concurrent request recorded the day while this one was being verified
        db.rollback()
        raise AppError(409, "ALREADY_MARKED", "Attendance is already marked for today.")
    record.check_in_at, record.latitude, record.longitude = now, latitude, longitude
    record.gps_accuracy_m, record.distance_m = accuracy, location["distance_m"]
    record.similarity, record.face_verified = attempt.similarity, True
    record.location_verified = location["required"] and not outside
    record.outside_campus = outside
    record.status = LATE if now.time() > _clock(rules.late_after).replace(second=59) else PRESENT
    record.method = "FACE_GPS" if location["required"] else "FACE"
    db.add(attempt)
    try:
        db.commit()
    except IntegrityError:  # a concurrent request won the unique (user, day) slot
        db.rollback()
        raise AppError(409, "ALREADY_MARKED", "Attendance is already marked for today.") from None
    return record


def can_retake_check_in(record: Attendance) -> bool:
    """Only a same-day check-in flagged as off campus, not yet checked out."""
    return bool(record.outside_campus and record.check_out_at is None
                and record.attendance_date == now_local().date())


def can_retake_check_out(record: Attendance) -> bool:
    return bool(record.check_out_outside and record.check_out_at
                and record.attendance_date == now_local().date())


def check_out(
    db: Session,
    faces: FaceService,
    user: User,
    image_bytes: bytes,
    latitude: Optional[float],
    longitude: Optional[float],
    accuracy: Optional[float],
    ip: str = "",
) -> Attendance:
    """Close today's record after the same location and face checks."""

    def precondition(now: datetime, rules: AttendanceSettings):
        record = today_record(db, user)
        if record is None or record.check_in_at is None:
            return 409, "NOT_CHECKED_IN", "Check in before checking out."
        if record.check_out_at and not can_retake_check_out(record):
            return 409, "ALREADY_CHECKED_OUT", "You have already checked out today."
        return None

    attempt, location = _verify_evidence(db, faces, user, image_bytes, latitude, longitude, accuracy, ip,
                                         precondition)
    record = today_record(db, user)
    retake = record.check_out_at is not None
    # Conditional update: of two concurrent requests only one can close the day.
    unchanged = Attendance.check_out_outside.is_(True) if retake else Attendance.check_out_at.is_(None)
    done = db.execute(
        update(Attendance).where(Attendance.id == record.id, unchanged)
        .values(check_out_at=attempt.attempted_at, check_out_latitude=latitude, check_out_longitude=longitude,
                check_out_distance_m=location["distance_m"], check_out_outside=not location["ok"],
                retake_count=Attendance.retake_count + int(retake))
    ).rowcount
    if not done:
        db.rollback()
        raise AppError(409, "ALREADY_CHECKED_OUT", "You have already checked out today.")
    db.add(attempt)
    db.commit()
    db.refresh(record)
    return record


def add_ping(db: Session, user: User, latitude: float, longitude: float, accuracy: float) -> bool:
    """Store an on-duty position. Returns False when throttled."""
    if not get_settings(db).track_employee_location:
        raise AppError(403, "TRACKING_OFF", "Location tracking is switched off.")
    if not user.location_consent_at:
        raise AppError(403, "CONSENT_REQUIRED", "Allow location sharing first.")
    record = today_record(db, user)
    if record is None or record.check_in_at is None or record.check_out_at:
        raise AppError(409, "NOT_ON_DUTY", "Location is only recorded between check-in and check-out.")
    now = now_local()
    last = db.scalar(select(func.max(LocationPing.at)).where(LocationPing.attendance_id == record.id))
    if last and (now - last).total_seconds() < 45:
        return False
    place = get_location(db)
    distance = None
    if place.latitude is not None:
        distance = round(haversine_m(latitude, longitude, place.latitude, place.longitude), 1)
    db.add(LocationPing(attendance_id=record.id, at=now, latitude=latitude, longitude=longitude,
                        accuracy_m=accuracy, distance_m=distance,
                        inside=None if distance is None else distance <= place.radius_m))
    db.commit()
    return True


def serialize_ping(ping: LocationPing) -> dict[str, Any]:
    return {"at": iso_local(ping.at), "latitude": ping.latitude, "longitude": ping.longitude,
            "accuracy_m": ping.accuracy_m, "distance_m": ping.distance_m, "inside": ping.inside}


def purge_pings(db: Session, days: int) -> int:
    removed = db.execute(delete(LocationPing).where(LocationPing.at < now_local() - timedelta(days=days))).rowcount
    db.commit()
    return removed


def worked_minutes(record: Attendance) -> Optional[int]:
    if not (record.check_in_at and record.check_out_at):
        return None
    return int((record.check_out_at - record.check_in_at).total_seconds() // 60)


def serialize_record(record: Attendance) -> dict[str, Any]:
    return {
        "id": record.id, "user_id": record.user_id, "date": record.attendance_date.isoformat(),
        "check_in_at": iso_local(record.check_in_at), "status": record.status, "method": record.method,
        "check_out_at": iso_local(record.check_out_at), "worked_minutes": worked_minutes(record),
        "latitude": record.latitude, "longitude": record.longitude, "gps_accuracy_m": record.gps_accuracy_m,
        "outside_campus": record.outside_campus, "check_out_outside": record.check_out_outside,
        "retake_count": record.retake_count, "can_retake_check_in": can_retake_check_in(record),
        "can_retake_check_out": can_retake_check_out(record),
        "distance_m": record.distance_m, "similarity": record.similarity,
        "check_out_distance_m": record.check_out_distance_m,
        "face_verified": record.face_verified, "location_verified": record.location_verified,
        "created_at": iso_local(record.created_at),
    }


class Calendar:
    """Working-day rules, loaded once and applied to many users."""

    def __init__(self, db: Session, now: Optional[datetime] = None) -> None:
        self.now = now or now_local()
        rules = get_settings(db)
        self.off = weekly_off(rules)
        self.closes = _clock(rules.closes_at)
        self.holidays = {h.day: h.name for h in db.scalars(select(Holiday))}
        self.leave: set[tuple[int, date]] = set()
        for row in db.scalars(select(LeaveRequest).where(LeaveRequest.status == LEAVE_APPROVED)):
            self.leave.update((row.user_id, day) for day in days_between(row.start_date, row.end_date))
        year = db.scalar(select(AcademicYear).where(AcademicYear.is_current.is_(True)))
        self.year_start = year.start_date if year else None
        self.year_end = year.end_date if year else None

    def is_working(self, day: date) -> bool:
        if day.weekday() in self.off or day in self.holidays:
            return False
        return self.year_end is None or day <= self.year_end

    def window_start(self, user: User) -> date:
        """First day the user can be counted absent."""
        start = user.created_at.date()
        joining = user.profile.joining_date if user.profile else None
        if joining and joining > start:
            start = joining
        if self.year_start and self.year_start > start:
            start = self.year_start
        return start

    def status(self, user: User, day: date, record: Optional[Attendance]) -> str:
        """PRESENT/LATE/ABSENT/REJECTED, or HOLIDAY, WEEKEND, PENDING, UPCOMING, NONE."""
        if record is not None:
            return record.status
        today = self.now.date()
        if (user.id, day) in self.leave and self.is_working(day):
            return LEAVE
        if day > today:
            return "UPCOMING"
        if day < self.window_start(user) or (user.deactivated_at and day > user.deactivated_at.date()):
            return "NONE"
        if day in self.holidays:
            return "HOLIDAY"
        if not self.is_working(day):
            return "WEEKEND"
        if day == today and self.now.time() <= self.closes:
            return "PENDING"
        return ABSENT


def days_between(start: date, end: date) -> Iterable[date]:
    for offset in range((end - start).days + 1):
        yield start + timedelta(days=offset)


def records_between(db: Session, start: date, end: date,
                    user_ids: Optional[list[int]] = None) -> dict[tuple[int, date], Attendance]:
    query = select(Attendance).where(Attendance.attendance_date.between(start, end))
    if user_ids is not None:
        query = query.where(Attendance.user_id.in_(user_ids))
    return {(r.user_id, r.attendance_date): r for r in db.scalars(query)}


def summarize(calendar: Calendar, user: User, start: date, end: date,
              records: dict[tuple[int, date], Attendance]) -> dict[str, Any]:
    """Percentage = attended working days / counted working days in the range.

    LATE counts as attended. Today is not counted until it is marked or the
    attendance window closes. Attendance on a non-working day is ignored.
    """
    counts = {"working_days": 0, "present_days": 0, "absent_days": 0, "late_days": 0, "leave_days": 0}
    for day in days_between(start, min(end, calendar.now.date())):
        if not calendar.is_working(day):
            continue
        status = calendar.status(user, day, records.get((user.id, day)))
        if status in ATTENDED:
            counts["working_days"] += 1
            counts["present_days"] += 1
            counts["late_days"] += status == LATE
        elif status in (ABSENT, REJECTED):
            counts["working_days"] += 1
            counts["absent_days"] += 1
        elif status == LEAVE:  # approved leave counts neither for nor against
            counts["leave_days"] += 1
    total = counts["working_days"]
    counts["percentage"] = round(100 * counts["present_days"] / total, 1) if total else None
    return counts


def month_bounds(month: Optional[str]) -> tuple[date, date]:
    try:
        first = datetime.strptime(month, "%Y-%m").date() if month else now_local().date().replace(day=1)
    except ValueError:
        raise AppError(422, "INVALID_MONTH", "Month must look like 2026-01.") from None
    last = (first.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    return first, last


def apply_correction(db: Session, actor: User, user: User, day: date, status: str,
                     reason: str, ip: str = "", check_in: Optional[str] = None,
                     check_out: Optional[str] = None) -> Attendance:
    """Admin override with a mandatory reason and before/after audit values."""
    reason = reason.strip()
    if len(reason) < 5:
        raise AppError(422, "REASON_REQUIRED", "Give a reason of at least 5 characters.")
    if day > now_local().date():
        raise AppError(422, "FUTURE_DATE", "Attendance cannot be recorded for a future date.")
    record = db.scalar(select(Attendance).where(Attendance.user_id == user.id, Attendance.attendance_date == day))
    old = None
    if record is None:
        record = Attendance(user_id=user.id, attendance_date=day, created_at=now_local(), method="MANUAL",
                            status=status)
        db.add(record)
    else:
        old = {"status": record.status, "method": record.method,
               "check_in_at": iso_local(record.check_in_at), "check_out_at": iso_local(record.check_out_at)}
        record.status, record.method = status, "MANUAL"
    if status not in ATTENDED:
        record.check_in_at = record.check_out_at = None
    else:
        if check_in:
            record.check_in_at = datetime.combine(day, _clock(check_in))
        if check_out:
            record.check_out_at = datetime.combine(day, _clock(check_out))
        if record.check_out_at and not record.check_in_at:
            raise AppError(422, "INVALID_TIMES", "Enter a login time before a logout time.")
        if record.check_out_at and record.check_out_at <= record.check_in_at:
            raise AppError(422, "INVALID_TIMES", "Logout must be after login.")
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise AppError(409, "ALREADY_MARKED", "A record for that day was just created. Reload and retry.") from None
    record.outside_campus = record.check_out_outside = False
    audit(db, actor, "attendance.correct", "attendance", record.id, old=old,
          new={"status": status, "method": "MANUAL", "date": day.isoformat(), "user_id": user.id,
               "check_in_at": iso_local(record.check_in_at), "check_out_at": iso_local(record.check_out_at)},
          reason=reason, ip=ip)
    db.commit()
    return record
