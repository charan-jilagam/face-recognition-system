"""Request bodies for the attendance API."""

from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LoginIn(Strict):
    identifier: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordIn(Strict):
    current_password: str = Field(max_length=128)
    new_password: str = Field(max_length=128)


class ResetPasswordIn(Strict):
    token: str = Field(max_length=200)
    new_password: str = Field(max_length=128)


class MemberFields(Strict):
    phone: Optional[str] = Field(None, max_length=20)
    department_id: Optional[int] = None
    joining_date: Optional[date] = None
    # students
    roll_number: Optional[str] = Field(None, max_length=40)
    course: Optional[str] = Field(None, max_length=80)
    year: Optional[int] = Field(None, ge=1, le=8)
    section: Optional[str] = Field(None, max_length=10)
    academic_year_id: Optional[int] = None
    # faculty and staff
    designation: Optional[str] = Field(None, max_length=80)


class MemberCreate(MemberFields):
    code: str = Field(max_length=40)
    name: str = Field(max_length=120)
    email: str = Field(max_length=254)
    password: Optional[str] = Field(None, max_length=128)


class MemberUpdate(MemberFields):
    name: Optional[str] = Field(None, max_length=120)
    email: Optional[str] = Field(None, max_length=254)
    is_active: Optional[bool] = None


class AdminCreate(Strict):
    code: str = Field(max_length=40)
    name: str = Field(max_length=120)
    email: str = Field(max_length=254)


class ActiveIn(Strict):
    is_active: bool


class DepartmentIn(Strict):
    code: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=120)
    is_active: bool = True


class AcademicYearIn(Strict):
    name: str = Field(min_length=1, max_length=20)
    start_date: date
    end_date: date
    is_current: bool = False


class HolidayIn(Strict):
    day: date
    name: str = Field(min_length=1, max_length=120)


Clock = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")


class SettingsIn(Strict):
    opens_at: str = Clock
    late_after: str = Clock
    closes_at: str = Clock
    weekly_off: list[int] = Field(max_length=6)
    max_gps_accuracy_m: float = Field(ge=10, le=500)
    allow_outside_campus: bool = True
    similarity_threshold: Optional[float] = Field(None, ge=0.35, le=0.8)
    face_retention_days: int = Field(ge=0, le=3650)
    attempt_retention_days: int = Field(ge=30, le=3650)
    track_employee_location: bool = True


class LocationIn(Strict):
    name: str = Field(max_length=160)
    address: str = Field(max_length=400)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    radius_m: float = Field(ge=20, le=5000)
    is_enabled: bool


Status = Literal["PRESENT", "LATE", "ABSENT", "REJECTED"]


ClockTime = Optional[str]


class CorrectionIn(Strict):
    status: Status
    reason: str = Field(max_length=500)
    check_in: ClockTime = Field(None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    check_out: ClockTime = Field(None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")


class ManualIn(CorrectionIn):
    user_id: int
    date: date


class OtpRequestIn(Strict):
    identifier: str = Field(min_length=1, max_length=254)


class OtpResetIn(OtpRequestIn):
    code: str = Field(pattern=r"^\d{6}$")
    new_password: str = Field(max_length=128)


class ConsentIn(Strict):
    consent: bool


class PingIn(Strict):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    accuracy: float = Field(ge=0, le=10000)


class LeaveIn(Strict):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    leave_type: Literal["CASUAL", "SICK", "ON_DUTY", "OTHER"]
    from_: date = Field(alias="from")
    to: date
    reason: str = Field(max_length=500)


class LeaveDecisionIn(Strict):
    approve: bool
    note: str = Field("", max_length=500)
