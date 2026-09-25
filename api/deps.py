"""Shared FastAPI dependencies: API-key auth and access to the long-lived
detector/embedder/RecognitionEngine singletons created at server startup.
"""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Header, HTTPException, Request, status

from app import config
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


def verify_api_key(x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> None:
    """Reject the request if FRS_API_KEY is configured and doesn't match.

    When config.API_KEY is empty (the default), auth is disabled -- fine for
    local development, but set FRS_API_KEY before exposing this API beyond
    localhost. See README.md "Web + Mobile API" for details.
    """
    if not config.API_KEY:
        return
    if x_api_key != config.API_KEY:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or missing API key.")
