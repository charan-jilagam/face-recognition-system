"""Environment-driven settings for the attendance application."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

from app import config

TIMEZONE_NAME = "Asia/Kolkata"
SESSION_MINUTES = int(os.environ.get("FRS_SESSION_MINUTES", "480"))
COOKIE_NAME = "frs_token"
# "auto" marks the cookie Secure whenever the request arrived over HTTPS.
COOKIE_SECURE = os.environ.get("FRS_COOKIE_SECURE", "auto").lower()
MAX_UPLOAD_BYTES = int(os.environ.get("FRS_MAX_UPLOAD_BYTES", str(5 * 1024 * 1024)))
MAX_CSV_BYTES = 1024 * 1024
MAX_CSV_ROWS = 1000
# The pre-existing /api/persons and /api/recognize routes need an admin session
# or the API key. Set to 1 only on an isolated development machine.
LEGACY_API_OPEN = os.environ.get("FRS_LEGACY_API_OPEN", "0") == "1"


def jwt_secret() -> str:
    """FRS_JWT_SECRET, or a random secret persisted next to the database."""
    value = os.environ.get("FRS_JWT_SECRET", "")
    if value:
        if len(value) < 32:
            raise RuntimeError("FRS_JWT_SECRET must be at least 32 characters.")
        return value
    path: Path = config.DATA_DIR / ".jwt_secret"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return path.read_text().strip()
    with os.fdopen(fd, "w") as handle:
        generated = secrets.token_urlsafe(48)
        handle.write(generated)
    return generated
