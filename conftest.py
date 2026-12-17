"""Ensures the project root is on sys.path so `import app...` works under pytest
without requiring an editable install.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


# -- fixtures for the attendance API tests ------------------------------------

from datetime import datetime  # noqa: E402
from zoneinfo import ZoneInfo  # noqa: E402

import pytest  # noqa: E402


@pytest.fixture()
def clock(monkeypatch):
    """Freeze the server clock; call clock("2026-03-10 09:00") to move it."""
    from app.college import core

    current = {}

    def set_time(text: str) -> None:
        current["now"] = datetime.fromisoformat(text).replace(tzinfo=ZoneInfo("Asia/Kolkata"))

    set_time("2026-03-10 09:00")  # a Tuesday
    monkeypatch.setattr(core, "_server_time", lambda: current["now"])
    return set_time


@pytest.fixture()
def app_client(tmp_path, monkeypatch, clock):
    """The real FastAPI app on a temporary database with stub face models."""
    from fastapi.testclient import TestClient

    import api.main
    from app import config
    from app.college import settings
    from tests.college_support import StubDetector, StubEmbedder

    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "FACES_DIR", tmp_path / "faces")
    monkeypatch.setattr(config, "DATABASE_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(config, "API_KEY", "")
    monkeypatch.setattr(settings, "LEGACY_API_OPEN", False)
    monkeypatch.setenv("FRS_JWT_SECRET", "test-secret-" * 4)
    # Tests must never send real email, whatever a developer's .env contains.
    monkeypatch.setenv("BREVO_API_KEY", "")
    monkeypatch.setenv("EMAIL_FROM", "")
    monkeypatch.setenv("GOOGLE_MAPS_API_KEY", "")
    monkeypatch.setattr(api.main, "FaceDetector", StubDetector)
    monkeypatch.setattr(api.main, "FaceEmbedder", StubEmbedder)
    with TestClient(api.main.app) as client:
        yield client
