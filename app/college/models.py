"""ORM models.

``persons`` and ``face_embeddings`` are the face engine's own tables, mapped here
with the exact same columns. A person's ID code and name live only in
``persons``; ``users`` adds login and contact data on top of that identity.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

ADMIN, FACULTY, STAFF, STUDENT = "ADMIN", "FACULTY", "STAFF", "STUDENT"
ROLES = (ADMIN, FACULTY, STAFF, STUDENT)
MEMBER_ROLES = (STUDENT, FACULTY, STAFF)
PRESENT, LATE, ABSENT, REJECTED = "PRESENT", "LATE", "ABSENT", "REJECTED"
STATUSES = (PRESENT, LATE, ABSENT, REJECTED)
LEAVE = "LEAVE"  # derived from an approved request, never stored on attendance
LEAVE_PENDING, LEAVE_APPROVED, LEAVE_REJECTED, LEAVE_CANCELLED = "PENDING", "APPROVED", "REJECTED", "CANCELLED"

# Tables owned by the face engine; migrations must never create or alter them.
ENGINE_TABLES = {"persons", "face_embeddings"}


class Base(DeclarativeBase):
    pass


class Person(Base):
    __tablename__ = "persons"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    person_code: Mapped[str] = mapped_column(Text, unique=True)
    name: Mapped[str] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(Text)


class FaceEmbedding(Base):
    __tablename__ = "face_embeddings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("persons.id", ondelete="CASCADE"), index=True)
    angle: Mapped[str] = mapped_column(Text)
    embedding: Mapped[bytes] = mapped_column(LargeBinary)
    image_path: Mapped[str] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(Text)


class Department(Base):
    __tablename__ = "departments"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class AcademicYear(Base):
    __tablename__ = "academic_years"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(20), unique=True)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    is_current: Mapped[bool] = mapped_column(Boolean, default=False)


class Holiday(Base):
    __tablename__ = "holidays"
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("persons.id", ondelete="RESTRICT"), unique=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    phone: Mapped[str] = mapped_column(String(20), default="")
    role: Mapped[str] = mapped_column(String(10), index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=True)
    token_version: Mapped[int] = mapped_column(Integer, default=0)
    consent_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    consent_recorded_by: Mapped[Optional[int]] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    deactivated_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    location_consent_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    person: Mapped[Person] = relationship(lazy="joined")
    student: Mapped[Optional["Student"]] = relationship(lazy="joined", cascade="all, delete-orphan")
    faculty: Mapped[Optional["Faculty"]] = relationship(lazy="joined", cascade="all, delete-orphan")
    staff: Mapped[Optional["Staff"]] = relationship(lazy="joined", cascade="all, delete-orphan")

    @property
    def profile(self):
        return self.student or self.faculty or self.staff


class _Profile:
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    department_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"), index=True
    )
    joining_date: Mapped[Optional[date]] = mapped_column(Date)


class Student(_Profile, Base):
    __tablename__ = "students"
    roll_number: Mapped[str] = mapped_column(String(40), unique=True)
    course: Mapped[str] = mapped_column(String(80), default="")
    year: Mapped[Optional[int]] = mapped_column(Integer)
    section: Mapped[str] = mapped_column(String(10), default="")
    academic_year_id: Mapped[Optional[int]] = mapped_column(ForeignKey("academic_years.id", ondelete="SET NULL"))


class Faculty(_Profile, Base):
    __tablename__ = "faculty"
    designation: Mapped[str] = mapped_column(String(80), default="")


class Staff(_Profile, Base):
    __tablename__ = "staff"
    designation: Mapped[str] = mapped_column(String(80), default="")


class Attendance(Base):
    __tablename__ = "attendance"
    __table_args__ = (UniqueConstraint("user_id", "attendance_date", name="uq_attendance_user_day"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    attendance_date: Mapped[date] = mapped_column(Date, index=True)
    check_in_at: Mapped[Optional[datetime]] = mapped_column(DateTime)  # Asia/Kolkata wall time
    check_out_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    check_out_latitude: Mapped[Optional[float]] = mapped_column(Float)
    check_out_longitude: Mapped[Optional[float]] = mapped_column(Float)
    check_out_distance_m: Mapped[Optional[float]] = mapped_column(Float)
    latitude: Mapped[Optional[float]] = mapped_column(Float)
    longitude: Mapped[Optional[float]] = mapped_column(Float)
    gps_accuracy_m: Mapped[Optional[float]] = mapped_column(Float)
    distance_m: Mapped[Optional[float]] = mapped_column(Float)
    similarity: Mapped[Optional[float]] = mapped_column(Float)
    face_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    location_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    outside_campus: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", index=True)
    check_out_outside: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    retake_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    status: Mapped[str] = mapped_column(String(10), index=True)
    method: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime)


class AttendanceAttempt(Base):
    """Every verification attempt, accepted or not. Holds no images."""

    __tablename__ = "attendance_attempts"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    attempted_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    accepted: Mapped[bool] = mapped_column(Boolean)
    code: Mapped[str] = mapped_column(String(40))
    latitude: Mapped[Optional[float]] = mapped_column(Float)
    longitude: Mapped[Optional[float]] = mapped_column(Float)
    gps_accuracy_m: Mapped[Optional[float]] = mapped_column(Float)
    distance_m: Mapped[Optional[float]] = mapped_column(Float)
    similarity: Mapped[Optional[float]] = mapped_column(Float)
    image_sha256: Mapped[Optional[str]] = mapped_column(String(64), index=True)
    flags: Mapped[str] = mapped_column(String(200), default="")
    ip_address: Mapped[str] = mapped_column(String(64), default="")


class CollegeLocation(Base):
    __tablename__ = "college_locations"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160), default="")
    address: Mapped[str] = mapped_column(String(400), default="")
    latitude: Mapped[Optional[float]] = mapped_column(Float)
    longitude: Mapped[Optional[float]] = mapped_column(Float)
    radius_m: Mapped[float] = mapped_column(Float, default=200.0)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime)


class AttendanceSettings(Base):
    __tablename__ = "attendance_settings"
    id: Mapped[int] = mapped_column(primary_key=True)
    opens_at: Mapped[str] = mapped_column(String(5), default="07:00")
    late_after: Mapped[str] = mapped_column(String(5), default="09:15")
    closes_at: Mapped[str] = mapped_column(String(5), default="18:00")
    weekly_off: Mapped[str] = mapped_column(String(20), default="6")  # Monday=0
    max_gps_accuracy_m: Mapped[float] = mapped_column(Float, default=75.0)
    similarity_threshold: Mapped[Optional[float]] = mapped_column(Float)
    face_retention_days: Mapped[int] = mapped_column(Integer, default=30)
    attempt_retention_days: Mapped[int] = mapped_column(Integer, default=180)
    track_employee_location: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    allow_outside_campus: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime, index=True)
    actor_id: Mapped[Optional[int]] = mapped_column(Integer, index=True)
    actor_label: Mapped[str] = mapped_column(String(200), default="")
    action: Mapped[str] = mapped_column(String(60), index=True)
    entity: Mapped[str] = mapped_column(String(40), default="")
    entity_id: Mapped[str] = mapped_column(String(40), default="")
    old_value: Mapped[Optional[dict]] = mapped_column(JSON)
    new_value: Mapped[Optional[dict]] = mapped_column(JSON)
    reason: Mapped[str] = mapped_column(String(500), default="")
    ip_address: Mapped[str] = mapped_column(String(64), default="")


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime)


class LocationPing(Base):
    """Position of an employee between check-in and check-out."""

    __tablename__ = "location_pings"
    id: Mapped[int] = mapped_column(primary_key=True)
    attendance_id: Mapped[int] = mapped_column(ForeignKey("attendance.id", ondelete="CASCADE"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime, index=True)
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    accuracy_m: Mapped[float] = mapped_column(Float)
    distance_m: Mapped[Optional[float]] = mapped_column(Float)
    inside: Mapped[Optional[bool]] = mapped_column(Boolean)


class LeaveRequest(Base):
    __tablename__ = "leave_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    leave_type: Mapped[str] = mapped_column(String(20))
    start_date: Mapped[date] = mapped_column(Date, index=True)
    end_date: Mapped[date] = mapped_column(Date, index=True)
    reason: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(10), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    decided_by: Mapped[Optional[int]] = mapped_column(Integer)
    decision_note: Mapped[str] = mapped_column(String(500), default="")


class EmailOtp(Base):
    __tablename__ = "email_otps"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime)


class EmailLog(Base):
    """Delivery status of every message. Bodies (which may hold codes) are not kept."""

    __tablename__ = "email_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime, index=True)
    recipient: Mapped[str] = mapped_column(String(254))
    subject: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(10))
    error: Mapped[str] = mapped_column(String(300), default="")


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime)
    title: Mapped[str] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(String(300))
    url: Mapped[str] = mapped_column(String(120))
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime)


class PushSubscription(Base):
    """One browser that asked for alerts. Belongs to whoever is signed in on it."""

    __tablename__ = "push_subscriptions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    endpoint: Mapped[str] = mapped_column(String(600), unique=True)
    p256dh: Mapped[str] = mapped_column(String(200))
    auth: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime)
