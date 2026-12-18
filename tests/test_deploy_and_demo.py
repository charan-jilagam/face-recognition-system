"""Path prefix (IIS publishes the app under /face-recognition) and the demo data script."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.college.database import database_url, make_engine, make_session_factory
from app.college.models import Attendance, LeaveRequest, Person, User


def _seed_module():
    path = Path(__file__).resolve().parent.parent / "scripts" / "seed_demo.py"
    spec = importlib.util.spec_from_file_location("seed_demo", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_app_answers_with_and_without_the_path_prefix(app_client):
    published = TestClient(app_client.app, root_path="/face-recognition")
    assert published.get("/face-recognition/api/health").status_code == 200
    assert published.get("/api/health").status_code == 200
    assert published.get("/face-recognition/api/nothing").status_code == 404


def test_demo_data_can_be_added_once_and_removed(app_client):
    seed = _seed_module()
    factory = make_session_factory(make_engine(database_url()))
    with factory() as db:
        seed.build(db, "Demo@12345")
        users = db.scalar(select(func.count(User.id)))
        assert users == 26
        assert db.scalar(select(func.count(Attendance.id))) > 300
        assert db.scalar(select(func.count(LeaveRequest.id))) >= 8
        seed.build(db, "Demo@12345")  # a second run changes nothing
        assert db.scalar(select(func.count(User.id))) == users
    login = app_client.post("/api/auth/login", json={"identifier": "DEMO-A01", "password": "Demo@12345"})
    assert login.status_code == 200
    with factory() as db:
        seed.remove(db)
        assert db.scalar(select(func.count(User.id))) == 0
        assert db.scalar(select(func.count(Person.id))) == 0
        assert db.scalar(select(func.count(Attendance.id))) == 0
