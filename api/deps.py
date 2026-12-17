"""Shared FastAPI dependencies: API-key auth and access to the long-lived
detector/embedder/RecognitionEngine singletons created at server startup.
"""

from __future__ import annotations

import hmac
from dataclasses import dataclass

from fastapi import Header, HTTPException, Request, status

from api.security import authenticate
from app import config
from app.college import settings as college_settings
from app.college.core import AppError
from app.college.models import ADMIN
from app.face.detector import FaceDetector
from app.face.embedder import FaceEmbedder
from app.face.recognition import RecognitionEngine


@dataclass
class AppState:
    """Long-lived objects created once at server startup (see api/main.py's
    lifespan) and reused across every request -- loading the ONNX models
    is the expensive part, so this must not happen per-request.
    """

    detector: FaceDetector
    embedder: FaceEmbedder
    engine: RecognitionEngine


def get_state(request: Request) -> AppState:
    """Retrieve the AppState attached to the FastAPI app at startup."""
    return request.app.state.frs  # type: ignore[no-any-return]


def verify_api_key(request: Request, x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> None:
    """Guard the original person/recognition routes.

    They can add, delete and identify faces, so they need either the
    FRS_API_KEY header or a signed-in administrator. FRS_LEGACY_API_OPEN=1
    restores the old no-auth behaviour for isolated development.
    """
    if config.API_KEY and x_api_key and hmac.compare_digest(x_api_key.encode(), config.API_KEY.encode()):
        return
    if college_settings.LEGACY_API_OPEN and not config.API_KEY:
        return
    try:
        with request.app.state.sessions() as db:
            user = authenticate(request, db)
    except (AppError, AttributeError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or missing API key.") from None
    if user.role != ADMIN or user.must_change_password:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Administrator access required.")
