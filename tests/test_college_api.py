"""End-to-end API tests for the attendance application."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import func, select

from app.college.core import haversine_m
from app.college.database import database_url, make_engine, make_session_factory
from app.college.models import ADMIN, Attendance, FaceEmbedding
from app.college.people import create_account
from tests.college_support import face_png

CAMPUS = (17.4455, 78.3489)
PASSWORD = "Passw0rd123"
XHR = {"X-Requested-With": "XMLHttpRequest"}


class Api:
    """A thin client that authenticates with Bearer tokens."""

    def __init__(self, client):
        self.client = client
        with make_session_factory(make_engine(database_url()))() as db:
            admin = create_account(db, None, ADMIN, {"code": "ADM1", "name": "Admin", "email": "admin@c.edu"}, PASSWORD)
            admin.must_change_password = False
            db.commit()
        self.admin = self.login("ADM1", PASSWORD)

    def login(self, identifier, password):
        response = self.client.post("/api/auth/login", json={"identifier": identifier, "password": password})
        assert response.status_code == 200, response.text
        self.client.cookies.clear()
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    def get(self, url, auth=None, **kwargs):
        return self.client.get(url, headers=auth or self.admin, **kwargs)

    def post(self, url, auth=None, **kwargs):
        return self.client.post(url, headers=auth or self.admin, **kwargs)

    def put(self, url, auth=None, **kwargs):
        return self.client.put(url, headers=auth or self.admin, **kwargs)

    def delete(self, url, auth=None):
        return self.client.delete(url, headers=auth or self.admin)

    def configure_campus(self, **extra):
        body = {"name": "Test College", "address": "Hyderabad", "latitude": CAMPUS[0], "longitude": CAMPUS[1],
                "radius_m": 200, "is_enabled": True, **extra}
        assert self.put("/api/location", json=body).status_code == 200

    def allow_outside(self, allowed):
        body = {k: v for k, v in self.get("/api/settings").json().items() if k not in ("holidays", "academic_years")}
        response = self.put("/api/settings", json={**body, "allow_outside_campus": allowed})
        assert response.status_code == 200, response.text

    def member(self, kind="students", code="S001", **extra):
        body = {"code": code, "name": f"Person {code}", "email": f"{code.lower()}@c.edu", "password": PASSWORD,
                **({"roll_number": f"R-{code}"} if kind == "students" else {"designation": "Lecturer"}), **extra}
        response = self.post(f"/api/{kind}", json=body)
        assert response.status_code == 201, response.text
        return response.json()

    def sign_in_member(self, code):
        auth = self.login(code, PASSWORD)
        response = self.post("/api/auth/change-password", auth,
                             json={"current_password": PASSWORD, "new_password": PASSWORD + "x"})
        assert response.status_code == 200
        return self.login(code, PASSWORD + "x")

    def enroll(self, user_id, identity, replace=False, consent=True):
        files = [("files", (f"{pose}_30.png" if pose != "front" else "front.png", face_png(identity, pose)))
                 for pose in ("front", "left", "right")]
        return self.post(f"/api/face/enroll/{user_id}", files=files,
                         data={"consent": str(consent).lower(), "replace": str(replace).lower()})

    def mark(self, auth, identity, position=CAMPUS, accuracy=10, image=None, faces=1):
        data = {} if position is None else {"latitude": position[0], "longitude": position[1], "accuracy": accuracy}
        files = {"file": ("live.png", image or face_png(identity, faces=faces))}
        return self.post("/api/attendance/mark", auth, files=files, data=data)

    def ready_student(self, code="S001", identity=1):
        user = self.member(code=code)
        assert self.enroll(user["id"], identity).status_code == 200
        return user, self.sign_in_member(code)


@pytest.fixture()
def api_(app_client):
    api = Api(app_client)
    api.configure_campus()
    return api


def north_of_campus(metres):
    return (CAMPUS[0] + metres / 111_195, CAMPUS[1])


# -- authentication and authorisation -----------------------------------------


def test_login_rejects_bad_password_and_rate_limits(api_):
    body = {"identifier": "ADM1", "password": "wrong-password1"}
    codes = [api_.client.post("/api/auth/login", json=body).status_code for _ in range(7)]
    assert codes[:6] == [401] * 6 and codes[6] == 429


def test_cookie_session_requires_csrf_header_and_logout_revokes(api_):
    client = api_.client
    response = client.post("/api/auth/login", json={"identifier": "admin@c.edu", "password": PASSWORD})
    assert "httponly" in response.headers["set-cookie"].lower()
    assert "samesite=strict" in response.headers["set-cookie"].lower()
    token = response.json()["access_token"]
    assert client.get("/api/auth/me").status_code == 200
    assert client.post("/api/departments", json={"code": "CS", "name": "CS"}).json()["code"] == "CSRF"
    assert client.post("/api/departments", json={"code": "CS", "name": "CS"}, headers=XHR).status_code == 201
    assert client.post("/api/auth/logout", headers=XHR).status_code == 200
    client.cookies.clear()
    stale = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert stale.status_code == 401


def test_session_token_expires(api_, monkeypatch):
    from app.college import settings

    monkeypatch.setattr(settings, "SESSION_MINUTES", -1)
    auth = api_.login("ADM1", PASSWORD)
    assert api_.get("/api/auth/me", auth).json()["code"] == "SESSION_EXPIRED"


def test_temporary_password_must_be_changed(api_):
    api_.member()
    auth = api_.login("S001", PASSWORD)
    assert api_.get("/api/attendance/today", auth).json()["code"] == "PASSWORD_CHANGE_REQUIRED"


@pytest.mark.parametrize("url", ["/api/students", "/api/faculty", "/api/staff", "/api/attendance", "/api/audit-logs",
                                 "/api/dashboard/admin", "/api/settings", "/api/users",
                                 "/api/attendance/reports?from=2026-03-01&to=2026-03-10"])
def test_members_cannot_reach_admin_endpoints(api_, url):
    api_.member()
    auth = api_.sign_in_member("S001")
    assert api_.get(url, auth).status_code == 403
    assert api_.client.get(url).status_code == 401


def test_member_cannot_see_another_members_attendance(api_):
    first, first_auth = api_.ready_student("S001", 1)
    second, second_auth = api_.ready_student("S002", 2)
    record = api_.mark(first_auth, 1).json()
    assert api_.get(f"/api/attendance/history?user_id={first['id']}", second_auth).status_code == 403
    assert api_.get(f"/api/attendance/{record['id']}", second_auth).status_code == 404
    assert api_.get(f"/api/attendance/{record['id']}", first_auth).status_code == 200
    assert api_.get(f"/api/face/status/{first['id']}", second_auth).status_code == 403
    assert api_.delete(f"/api/face/{first['id']}", second_auth).status_code == 403


def test_deactivation_ends_sessions_and_blocks_login(api_):
    user, auth = api_.ready_student()
    assert api_.delete(f"/api/students/{user['id']}").status_code == 200
    assert api_.mark(auth, 1).status_code == 401
    login = api_.client.post("/api/auth/login", json={"identifier": "S001", "password": PASSWORD + "x"})
    assert login.json()["code"] == "ACCOUNT_INACTIVE"


def test_admin_reset_link_is_single_use(api_):
    user = api_.member()
    token = api_.post(f"/api/users/{user['id']}/reset-password").json()["reset_token"]
    body = {"token": token, "new_password": "Brandnew123"}
    assert api_.client.post("/api/auth/reset-password", json=body).status_code == 200
    assert api_.client.post("/api/auth/reset-password", json=body).status_code == 400
    api_.login("S001", "Brandnew123")


def test_legacy_face_routes_are_admin_only(api_):
    assert api_.client.get("/api/persons").status_code == 401
    user = api_.member()
    auth = api_.sign_in_member("S001")
    assert api_.get("/api/persons", auth).status_code == 403
    listed = api_.get("/api/persons")
    assert listed.status_code == 200
    person_id = next(p["id"] for p in listed.json() if p["person_code"] == user["code"])
    assert api_.delete(f"/api/persons/{person_id}").status_code == 409


# -- people management ----------------------------------------------------------


@pytest.mark.parametrize("kind", ["students", "faculty", "staff"])
def test_member_crud(api_, kind):
    department = api_.post("/api/departments", json={"code": "CSE", "name": "Computer Science"}).json()
    user = api_.member(kind, "M100", department_id=department["id"], joining_date="2026-01-05")
    assert user["department"] == "Computer Science"
    assert api_.get(f"/api/{kind}?q=M100").json()["total"] == 1
    assert api_.get(f"/api/{kind}?department_id=999").json()["total"] == 0
    updated = api_.put(f"/api/{kind}/{user['id']}", json={"name": "Renamed", "phone": "+91 9000000000"})
    assert updated.json()["name"] == "Renamed"
    assert api_.get(f"/api/{kind}/{user['id']}").json()["phone"] == "+91 9000000000"
    assert api_.delete(f"/api/{kind}/{user['id']}").status_code == 200
    assert api_.get(f"/api/{kind}?active=false").json()["total"] == 1


def test_duplicate_ids_roll_numbers_and_emails_are_refused(api_):
    api_.member(code="S001")
    base = {"code": "S002", "name": "X", "email": "s002@c.edu", "roll_number": "R-S002"}
    for change, code in [({"code": "s001"}, "DUPLICATE_ID"), ({"roll_number": "r-s001"}, "DUPLICATE_ROLL_NUMBER"),
                         ({"email": "S001@c.edu"}, "DUPLICATE_EMAIL")]:
        response = api_.post("/api/students", json={**base, **change})
        assert (response.status_code, response.json()["code"]) == (409, code)


def test_csv_import_and_export(api_):
    api_.post("/api/departments", json={"code": "CSE", "name": "Computer Science"})
    csv_text = ("code,name,email,roll_number,department_code,year\n"
                "S10,=Formula,s10@c.edu,R10,CSE,2\n"
                "S11,Bad Email,nope,R11,CSE,2\n"
                "S12,Bad Dept,s12@c.edu,R12,XXX,2\n")
    result = api_.post("/api/students/import", files={"file": ("s.csv", csv_text.encode())}).json()
    assert [c["code"] for c in result["created"]] == ["S10"]
    assert [e["line"] for e in result["errors"]] == [3, 4]
    exported = api_.get("/api/students/export").text
    assert "'=Formula" in exported and "password" not in exported.lower()


# -- face enrollment ------------------------------------------------------------


def test_enrollment_needs_consent_and_stores_no_images(api_, tmp_path):
    user = api_.member()
    assert api_.enroll(user["id"], 1, consent=False).json()["code"] == "CONSENT_REQUIRED"
    assert api_.enroll(user["id"], 1).json()["enrolled"] == 3
    status = api_.get(f"/api/face/status/{user['id']}").json()
    assert status["face_enrolled"] and status["face_images"] == 3 and status["consent_at"]
    with make_session_factory(make_engine(database_url()))() as db:
        assert set(db.scalars(select(FaceEmbedding.image_path))) == {"not-retained"}
    assert not list(tmp_path.rglob("*.png"))


def test_reenrollment_replaces_and_duplicates_are_refused(api_):
    first, second = api_.member(code="S001"), api_.member(code="S002")
    assert api_.enroll(first["id"], 1).status_code == 200
    assert api_.enroll(first["id"], 1).json()["code"] == "ALREADY_ENROLLED"
    assert api_.enroll(first["id"], 1, replace=True).status_code == 200
    assert api_.get(f"/api/face/status/{first['id']}").json()["face_images"] == 3
    assert api_.enroll(second["id"], 1).json()["code"] == "DUPLICATE_FACE"
    assert api_.delete(f"/api/face/{first['id']}").json()["deleted"] == 3
    assert api_.enroll(second["id"], 1).status_code == 200


def test_enrollment_rejects_mixed_people_and_multiple_faces(api_):
    user = api_.member()
    files = [("files", ("front.png", face_png(1))), ("files", ("left_30.png", face_png(2, "left"))),
             ("files", ("right_30.png", face_png(1, "right", faces=2)))]
    response = api_.post(f"/api/face/enroll/{user['id']}", files=files, data={"consent": "true"})
    assert response.json()["code"] == "ENROLLMENT_FAILED"
    assert [r["status"] for r in response.json()["results"]] == ["SUCCESS", "REJECTED", "REJECTED"]


def test_legacy_gallery_person_is_adopted_not_duplicated(api_):
    files = {"files": ("front.png", face_png(7))}
    legacy = api_.post("/api/persons", data={"person_code": "EMP001", "name": "Old Name"}, files=files)
    assert legacy.json()["success_count"] == 1
    user = api_.member("staff", "EMP001")
    assert user["face_enrolled"]
    assert sum(p["person_code"] == "EMP001" for p in api_.get("/api/persons").json()) == 1


# -- geofence -------------------------------------------------------------------


def test_haversine_known_distance():
    assert haversine_m(0, 0, 0, 1) == pytest.approx(111_195, rel=1e-4)
    assert haversine_m(*CAMPUS, *CAMPUS) == 0


def test_inside_radius_is_accepted(api_):
    _, auth = api_.ready_student()
    response = api_.mark(auth, 1, position=north_of_campus(190))
    assert response.status_code == 201, response.text
    record = response.json()
    assert record["status"] == "PRESENT" and record["location_verified"] and record["face_verified"]
    assert record["distance_m"] == pytest.approx(190, abs=2)
    assert record["check_in_at"] == "2026-03-10T09:00:00+05:30"


@pytest.mark.parametrize("kwargs,code", [
    ({"position": north_of_campus(260)}, "OUTSIDE_GEOFENCE"),
    ({"accuracy": 500}, "GPS_ACCURACY"),
    ({"accuracy": 0}, "GPS_ACCURACY"),
    ({"position": None}, "LOCATION_DENIED"),
])
def test_location_rejections_are_logged(api_, kwargs, code):
    api_.allow_outside(False)
    _, auth = api_.ready_student()
    response = api_.mark(auth, 1, **kwargs)
    assert (response.status_code, response.json()["code"]) == (403, code)
    assert api_.get("/api/attendance/today", auth).json()["record"] is None
    report = api_.get("/api/attendance/reports?type=rejected&from=2026-03-10&to=2026-03-10").json()
    assert report["rows"][0]["code_reason"] == code


def test_radius_is_configurable_and_restriction_can_be_disabled(api_):
    _, auth = api_.ready_student("S001", 1)
    api_.configure_campus(radius_m=300)
    assert api_.mark(auth, 1, position=north_of_campus(260)).status_code == 201
    _, other = api_.ready_student("S002", 2)
    api_.configure_campus(is_enabled=False)
    record = api_.mark(other, 2, position=None).json()
    assert record["status"] == "PRESENT" and record["location_verified"] is False


def test_client_cannot_dictate_status_or_time(api_):
    _, auth = api_.ready_student()
    files = {"file": ("live.png", face_png(1))}
    data = {"latitude": CAMPUS[0], "longitude": CAMPUS[1], "accuracy": 5, "status": "PRESENT",
            "distance_m": 0, "attendance_date": "2020-01-01", "face_verified": "true"}
    record = api_.post("/api/attendance/mark", auth, files=files, data=data).json()
    assert record["date"] == "2026-03-10"
    assert api_.post("/api/attendance/manual", auth, json={}).status_code == 403


# -- face recognition and attendance rules ------------------------------------------


@pytest.mark.parametrize("identity,faces,code", [
    (2, 1, "FACE_NOT_RECOGNIZED"), (9, 1, "FACE_NOT_RECOGNIZED"), (1, 0, "FACE_NOT_DETECTED"),
    (1, 2, "MULTIPLE_FACES"),
])
def test_face_rejections(api_, identity, faces, code):
    api_.ready_student("S002", 2)
    _, auth = api_.ready_student("S001", 1)
    assert api_.mark(auth, identity, faces=faces).json()["code"] == code


def test_unenrolled_user_is_rejected(api_):
    api_.member()
    auth = api_.sign_in_member("S001")
    assert api_.mark(auth, 1).json()["code"] == "FACE_NOT_ENROLLED"


def test_duplicate_and_replayed_captures_are_rejected(api_, clock):
    _, auth = api_.ready_student()
    image = face_png(1)
    assert api_.mark(auth, 1, image=image).status_code == 201
    assert api_.mark(auth, 1).json()["code"] == "ALREADY_MARKED"
    clock("2026-03-11 09:00")
    fresh = api_.login("S001", PASSWORD + "x")
    assert api_.mark(fresh, 1, image=image).json()["code"] == "REPLAYED_IMAGE"


def test_concurrent_requests_create_one_record(api_):
    _, auth = api_.ready_student()
    with ThreadPoolExecutor(max_workers=6) as pool:
        codes = sorted(pool.map(lambda _: api_.mark(auth, 1).status_code, range(6)))
    assert codes == [201, 409, 409, 409, 409, 409]
    with make_session_factory(make_engine(database_url()))() as db:
        assert db.scalar(select(func.count()).select_from(Attendance)) == 1


@pytest.mark.parametrize("moment,expected", [
    ("2026-03-10 09:15", "PRESENT"), ("2026-03-10 09:16", "LATE"), ("2026-03-10 19:00", "OUTSIDE_HOURS"),
    ("2026-03-10 05:00", "OUTSIDE_HOURS"),
])
def test_attendance_hours(api_, clock, moment, expected):
    _, auth = api_.ready_student()
    clock(moment)
    auth = api_.login("S001", PASSWORD + "x")
    body = api_.mark(auth, 1).json()
    assert body.get("status", body.get("code")) == expected


# -- history, reports, corrections, dashboards --------------------------------------


def test_percentage_counts_only_working_days(api_, clock):
    clock("2026-03-02 09:00")  # Monday; account is created here
    user, _ = api_.ready_student()
    api_.post("/api/holidays", json={"day": "2026-03-04", "name": "Holiday"})
    for day in ("2026-03-02", "2026-03-03", "2026-03-05"):
        clock(f"{day} 09:00")
        assert api_.mark(api_.login("S001", PASSWORD + "x"), 1).status_code == 201
    clock("2026-03-09 08:00")  # next Monday, still pending; Sunday the 8th is off
    history = api_.get("/api/attendance/history?month=2026-03", api_.login("S001", PASSWORD + "x")).json()
    # Working: 2,3,5,6,7 -> present 3, absent 2.
    assert history["summary"] == {"working_days": 5, "present_days": 3, "absent_days": 2, "late_days": 0, "leave_days": 0,
                                  "percentage": 60.0}
    by_date = {d["date"]: d["status"] for d in history["days"]}
    assert by_date["2026-03-04"] == "HOLIDAY" and by_date["2026-03-08"] == "WEEKEND"
    assert by_date["2026-03-09"] == "PENDING" and by_date["2026-03-10"] == "UPCOMING"
    assert by_date["2026-03-01"] == "NONE"


def test_reports_and_csv(api_, clock):
    api_.ready_student("S001", 1)
    _, auth = api_.ready_student("S002", 2)
    clock("2026-03-10 10:00")
    api_.mark(api_.login("S002", PASSWORD + "x"), 2)
    clock("2026-03-10 19:00")
    api_.admin = api_.login("ADM1", PASSWORD)
    span = "from=2026-03-10&to=2026-03-10"
    absent = api_.get(f"/api/attendance/reports?type=absent&{span}").json()
    assert [r["code"] for r in absent["rows"]] == ["S001"]
    late = api_.get(f"/api/attendance/reports?type=late&{span}").json()
    assert [r["code"] for r in late["rows"]] == ["S002"]
    for kind in ("summary", "detail", "department", "rejected"):
        response = api_.get(f"/api/attendance/reports?type={kind}&{span}&format=csv")
        assert response.status_code == 200 and response.headers["content-type"].startswith("text/csv")
    assert api_.get("/api/attendance?status=ABSENT").json()["total"] == 1
    assert api_.get("/api/attendance?from=2026-03-10&to=2026-03-01").status_code == 422


def test_admin_correction_requires_reason_and_is_audited(api_):
    user, auth = api_.ready_student()
    record = api_.mark(auth, 1).json()
    url = f"/api/attendance/{record['id']}/correct"
    assert api_.put(url, json={"status": "ABSENT", "reason": ""}).json()["code"] == "REASON_REQUIRED"
    assert api_.put(url, auth, json={"status": "PRESENT", "reason": "please"}).status_code == 403
    fixed = api_.put(url, json={"status": "ABSENT", "reason": "Proxy confirmed by faculty"}).json()
    assert (fixed["status"], fixed["method"]) == ("ABSENT", "MANUAL")
    entry = api_.get("/api/audit-logs?action=attendance.correct").json()["items"][0]
    assert entry["old"]["status"] == "PRESENT" and entry["new"]["status"] == "ABSENT"
    assert entry["reason"] == "Proxy confirmed by faculty"
    manual = api_.post("/api/attendance/manual", json={"user_id": user["id"], "date": "2026-03-09",
                                                       "status": "PRESENT", "reason": "Network outage"})
    assert manual.status_code == 201
    future = api_.post("/api/attendance/manual", json={"user_id": user["id"], "date": "2026-04-01",
                                                       "status": "PRESENT", "reason": "Network outage"})
    assert future.json()["code"] == "FUTURE_DATE"


def test_dashboards_reflect_real_records(api_):
    _, auth = api_.ready_student()
    api_.member("faculty", "F001")
    api_.mark(auth, 1)
    admin = api_.get("/api/dashboard/admin").json()
    assert admin["today"]["STUDENT"] == {"total": 1, "present": 1, "absent_or_pending": 0}
    assert admin["today"]["FACULTY"]["absent_or_pending"] == 1
    # Today is still open: one check-in must not read as 100% attendance.
    assert admin["overall_rate"] is None and len(admin["recent"]) == 1
    mine = api_.get("/api/dashboard/student", auth).json()
    assert mine["today"]["status"] == "PRESENT" and mine["month"]["summary"]["percentage"] == 100.0
    assert api_.get("/api/dashboard/employee", auth).status_code == 403


def test_trends_include_today_after_closing(api_, clock):
    _, auth = api_.ready_student()
    api_.member("faculty", "F001")
    api_.mark(auth, 1)
    clock("2026-03-10 18:30")
    admin = api_.get("/api/dashboard/admin", api_.login("ADM1", PASSWORD)).json()
    assert admin["overall_rate"] == 50.0
    assert admin["daily"][-1]["students"] == 100.0 and admin["daily"][-1]["faculty"] == 0.0


def test_retention_erases_templates_of_long_inactive_accounts(api_, clock):
    user, _ = api_.ready_student()
    api_.delete(f"/api/students/{user['id']}")
    clock("2026-05-01 09:00")
    api_.admin = api_.login("ADM1", PASSWORD)
    assert api_.post("/api/settings/run-retention").json()["face_profiles_erased"] == 1
    assert not api_.get(f"/api/face/status/{user['id']}").json()["face_enrolled"]


def test_precheck_guides_pose_and_uploads_are_validated(api_):
    response = api_.post("/api/face/precheck", files={"file": ("a.png", face_png(1, "left"))}).json()
    assert response["ready"] and response["pose"] == "left"
    bad = api_.post("/api/face/precheck", files={"file": ("a.png", b"<svg></svg>")})
    assert bad.status_code == 415
    big = api_.post("/api/face/precheck", files={"file": ("a.jpg", b"\xff\xd8\xff" + b"0" * 6_000_000)})
    assert big.status_code == 413


# -- check-out, manual entry, leave, location trail, email --------------------


class Outbox:
    def __init__(self):
        self.sent = []

    def send(self, to, name, subject, content, kind):
        self.sent.append({"to": to, "subject": subject, "content": content, "kind": kind})

    def close(self):
        pass


@pytest.fixture()
def outbox(api_):
    import api.main

    api.main.app.state.mailer = box = Outbox()
    return box


def _checkout(api_, auth, identity, position=CAMPUS, image=None):
    return api_.post("/api/attendance/checkout", auth,
                     files={"file": ("live.png", image or face_png(identity) + b"out")},
                     data={"latitude": position[0], "longitude": position[1], "accuracy": 10})


def test_checkout_records_total_time_and_emails(api_, clock, outbox):
    api_.allow_outside(False)
    _, auth = api_.ready_student()
    assert _checkout(api_, auth, 1).json()["code"] == "NOT_CHECKED_IN"
    assert api_.mark(auth, 1).status_code == 201
    clock("2026-03-10 17:30")
    away = _checkout(api_, auth, 1, position=(17.46, 78.3489), image=face_png(1) + b"far")
    assert away.json()["code"] == "OUTSIDE_GEOFENCE"
    assert _checkout(api_, auth, 2).status_code == 422
    done = _checkout(api_, auth, 1)
    assert done.status_code == 200, done.text
    assert done.json()["worked_minutes"] == 510
    assert _checkout(api_, auth, 1, image=face_png(1) + b"again").json()["code"] == "ALREADY_CHECKED_OUT"
    assert [m["kind"] for m in outbox.sent] == ["attendance.checkin", "attendance.checkout"]
    assert "8h 30m" in outbox.sent[-1]["content"]


def test_manual_attendance_with_times(api_, outbox):
    user = api_.member("faculty", "F001")
    body = {"user_id": user["id"], "date": "2026-03-10", "status": "PRESENT", "reason": "Forgot the phone",
            "check_in": "09:00", "check_out": "08:00"}
    assert api_.post("/api/attendance/manual", json=body).json()["code"] == "INVALID_TIMES"
    saved = api_.post("/api/attendance/manual", json={**body, "check_out": "17:00"})
    assert saved.status_code == 201, saved.text
    assert saved.json()["worked_minutes"] == 480 and saved.json()["method"] == "MANUAL"
    assert outbox.sent[-1]["to"] == "f001@c.edu"


def test_leave_approval_flow(api_, outbox):
    _, auth = api_.ready_student()
    body = {"leave_type": "SICK", "from": "2026-03-11", "to": "2026-03-12", "reason": "Fever and rest"}
    made = api_.post("/api/leaves", auth, json=body)
    assert made.status_code == 201, made.text
    assert api_.post("/api/leaves", auth, json=body).json()["code"] == "OVERLAP"
    leave_id = made.json()["id"]
    assert api_.post(f"/api/leaves/{leave_id}/decision", auth, json={"approve": True}).status_code == 403
    assert api_.post(f"/api/leaves/{leave_id}/decision", json={"approve": True, "note": "ok"}).status_code == 200
    assert api_.post(f"/api/leaves/{leave_id}/decision", json={"approve": False}).status_code == 409
    history = api_.get("/api/attendance/history?month=2026-03", auth).json()
    assert {d["date"]: d["status"] for d in history["days"]}["2026-03-11"] == "LEAVE"
    assert history["summary"]["leave_days"] == 0  # not yet reached
    assert [m["kind"] for m in outbox.sent] == ["leave.request", "leave.decision"]


def test_location_trail_needs_consent_and_duty(api_, clock):
    user = api_.member("faculty", "F001")
    assert api_.enroll(user["id"], 3).status_code == 200
    auth = api_.sign_in_member("F001")
    point = {"latitude": CAMPUS[0], "longitude": CAMPUS[1], "accuracy": 8}
    assert api_.post("/api/attendance/ping", auth, json=point).json()["code"] == "CONSENT_REQUIRED"
    assert api_.post("/api/attendance/location-consent", auth, json={"consent": True}).status_code == 200
    assert api_.post("/api/attendance/ping", auth, json=point).json()["code"] == "NOT_ON_DUTY"
    record = api_.mark(auth, 3).json()
    assert api_.post("/api/attendance/ping", auth, json=point).json() == {"stored": True}
    assert api_.post("/api/attendance/ping", auth, json=point).json() == {"stored": False}
    clock("2026-03-10 09:05")
    assert api_.post("/api/attendance/ping", auth, json={**point, "latitude": 17.46}).json() == {"stored": True}
    live = api_.get("/api/attendance/live").json()
    assert live[0]["code"] == "F001" and live[0]["last"]["inside"] is False
    trail = api_.get(f"/api/attendance/{record['id']}/trail").json()
    assert [p["inside"] for p in trail["points"]] == [True, False]
    _, student = api_.ready_student()
    assert api_.get(f"/api/attendance/{record['id']}/trail", student).status_code == 404
    assert api_.post("/api/attendance/ping", student, json=point).status_code == 403
    assert _checkout(api_, auth, 3).status_code == 200
    clock("2026-03-10 09:10")
    assert api_.post("/api/attendance/ping", auth, json=point).json()["code"] == "NOT_ON_DUTY"


def test_email_otp_reset(api_, outbox):
    import re

    api_.member(code="S001")
    unknown = api_.client.post("/api/auth/otp/request", json={"identifier": "nobody"})
    known = api_.client.post("/api/auth/otp/request", json={"identifier": "S001"})
    assert unknown.json() == known.json() and len(outbox.sent) == 1
    code = re.search(r">(\d{6})<", outbox.sent[0]["content"]).group(1)
    bad = {"identifier": "S001", "code": f"{(int(code) + 1) % 1_000_000:06d}", "new_password": "Newpass123"}
    assert api_.client.post("/api/auth/otp/reset", json=bad).json()["code"] == "INVALID_CODE"
    good = {**bad, "code": code}
    assert api_.client.post("/api/auth/otp/reset", json=good).status_code == 200
    assert api_.client.post("/api/auth/otp/reset", json=good).status_code == 400
    api_.login("S001", "Newpass123")


def test_mailer_sends_through_brevo_and_logs_without_body(api_, monkeypatch):
    import api.main
    from app.college import mailer
    from app.college.models import EmailLog

    calls = []

    class Reply:
        status_code, text = 201, ""

    monkeypatch.setenv("BREVO_API_KEY", "test-key")
    monkeypatch.setenv("EMAIL_FROM", "from@c.edu")
    monkeypatch.setattr(mailer.httpx, "post", lambda url, **kw: calls.append((url, kw)) or Reply())
    box = mailer.Mailer(api.main.app.state.sessions)
    box.send("a@c.edu", "A", "Hi", mailer.render("<b>x</b>", ["y"]), "test")
    box.close()
    assert calls[0][0] == mailer.BREVO_URL and calls[0][1]["headers"]["api-key"] == "test-key"
    assert "&lt;b&gt;x" in calls[0][1]["json"]["htmlContent"]
    with api.main.app.state.sessions() as db:
        assert [r.status for r in db.scalars(select(EmailLog))] == ["SENT"]
    assert api_.get("/api/email").json()["configured"] is True


def test_off_campus_check_in_is_flagged_and_can_be_retaken(api_, clock, outbox):
    _, auth = api_.ready_student()
    first = api_.mark(auth, 1, position=north_of_campus(900))
    assert first.status_code == 201, first.text
    assert first.json()["outside_campus"] and first.json()["can_retake_check_in"]
    assert not first.json()["location_verified"]
    assert api_.mark(auth, 2, position=CAMPUS).status_code == 422  # someone else's face still fails
    clock("2026-03-10 09:10")
    again = api_.mark(auth, 1).json()
    assert not again["outside_campus"] and again["retake_count"] == 1 and again["location_verified"]
    assert again["id"] == first.json()["id"]
    assert api_.mark(auth, 1).json()["code"] == "ALREADY_MARKED"  # verified records cannot be retaken
    clock("2026-03-10 17:00")
    out = _checkout(api_, auth, 1, position=north_of_campus(900)).json()
    assert out["check_out_outside"] and out["can_retake_check_out"]
    fixed = _checkout(api_, auth, 1, image=face_png(1) + b"2").json()
    assert not fixed["check_out_outside"]
    assert _checkout(api_, auth, 1, image=face_png(1) + b"3").json()["code"] == "ALREADY_CHECKED_OUT"


def test_weak_gps_is_accepted_but_flagged(api_):
    _, auth = api_.ready_student()
    assert api_.mark(auth, 1, accuracy=50000).json()["outside_campus"] is True


def test_outside_list_is_limited_by_role(api_):
    cs = api_.post("/api/departments", json={"code": "CS", "name": "Computer Science"}).json()
    ee = api_.post("/api/departments", json={"code": "EE", "name": "Electronics"}).json()
    for code, identity, dept in (("S001", 1, cs), ("S002", 2, ee)):
        user = api_.member(code=code, department_id=dept["id"])
        api_.enroll(user["id"], identity)
        assert api_.mark(api_.sign_in_member(code), identity, position=north_of_campus(900)).status_code == 201
    api_.member("faculty", "F001", department_id=cs["id"])
    faculty = api_.sign_in_member("F001")
    admin_rows = api_.get("/api/attendance/outside").json()
    assert {r["code"] for r in admin_rows} == {"S001", "S002"} and admin_rows[0]["position"]
    mine = api_.get("/api/attendance/outside", faculty).json()
    assert [r["code"] for r in mine] == ["S001"]
    assert "latitude" not in mine[0] and "position" not in mine[0]
    api_.member(code="S009")
    assert api_.get("/api/attendance/outside", api_.sign_in_member("S009")).status_code == 403


def test_notifications_reach_the_right_people(api_):
    cs = api_.post("/api/departments", json={"code": "CS", "name": "Computer Science"}).json()
    user = api_.member(code="S001", department_id=cs["id"])
    api_.enroll(user["id"], 1)
    student = api_.sign_in_member("S001")
    api_.member("faculty", "F001", department_id=cs["id"])
    api_.member("faculty", "F002")
    same, other = api_.sign_in_member("F001"), api_.sign_in_member("F002")
    assert api_.mark(student, 1, position=north_of_campus(900)).status_code == 201
    mine = api_.get("/api/notifications", student).json()
    assert mine["unread"] == 1 and mine["items"][0]["url"] == "/student/attendance"
    assert api_.get("/api/notifications", same).json()["items"][0]["title"] == "Outside campus"
    assert api_.get("/api/notifications", other).json()["items"] == []
    assert api_.get("/api/notifications").json()["items"][0]["url"] == "/admin/outside"
    assert api_.post("/api/notifications/read", student).json() == {"unread": 0}
    assert api_.get("/api/notifications").json()["unread"] == 1  # reading is per person


def test_push_subscription_only_accepts_browser_services(api_, monkeypatch):
    from app.college import push

    sent = []
    monkeypatch.setattr(push, "webpush", lambda sub, data, **kwargs: sent.append(sub["endpoint"]))
    _, auth = api_.ready_student()
    body = {"endpoint": "https://fcm.googleapis.com/fcm/send/abc", "keys": {"p256dh": "x" * 40, "auth": "y" * 16}}
    for bad in ("http://fcm.googleapis.com/x", "https://127.0.0.1/x", "https://evil.example/x",
                "https://fcm.googleapis.com.evil.example/x"):
        refused = api_.post("/api/notifications/subscribe", auth, json={**body, "endpoint": bad})
        assert refused.json()["code"] == "PUSH_UNSUPPORTED", bad
    assert api_.post("/api/notifications/subscribe", auth, json=body).status_code == 200
    assert len(api_.get("/api/notifications/push-key", auth).json()["key"]) > 80
    assert api_.mark(auth, 1).status_code == 201
    api_.client.app.state.notifier.pool.shutdown(wait=True)
    assert sent == [body["endpoint"]]


def test_app_works_behind_a_path_prefix():
    """The IIS rule forwards /face-recognition/... unchanged; the app must still answer."""
    import api.main

    sent: list[str] = []

    async def inner(scope, receive, send):
        sent.append(scope["path"])

    wrapped = api.main.StripPathPrefix(inner, "/face-recognition")
    import asyncio

    for path, expected in (("/face-recognition/api/health", "/api/health"), ("/face-recognition", "/"),
                           ("/face-recognition-other/x", "/face-recognition-other/x"), ("/api/health", "/api/health")):
        asyncio.run(wrapped({"type": "http", "path": path}, None, None))
        assert sent.pop() == expected
