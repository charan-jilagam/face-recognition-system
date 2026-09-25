"""FastAPI entry point.

Run with:
    uvicorn api.main:app --reload --host 0.0.0.0 --port 8000

Then:
    - Web UI:      http://localhost:8000/
    - API docs:    http://localhost:8000/docs   (interactive Swagger UI)
    - Health check: http://localhost:8000/api/health

See README.md "Web + Mobile API" for full setup, auth, and mobile-client
integration notes.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from api.deps import AppState
from api.routers import health, persons, recognize
from app import config
from app.database.db import initialize_database
from app.face.detector import FaceDetector
from app.face.embedder import FaceEmbedder
from app.face.recognition import RecognitionEngine
from app.logging_setup import configure_logging

logger = logging.getLogger(__name__)

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    config.ensure_directories()
    initialize_database()

    logger.info("Loading SCRFD detector and ArcFace embedder...")
    detector = FaceDetector()
    embedder = FaceEmbedder()
    engine = RecognitionEngine(
        detector=detector,
        embedder=embedder,
        threshold=config.RECOGNITION_THRESHOLD,
        aggregation=config.AGGREGATION_METHOD,
    )
    app.state.frs = AppState(detector=detector, embedder=embedder, engine=engine)
    logger.info("Startup complete. Gallery empty: %s", engine.is_gallery_empty())

    yield

    logger.info("Shutting down.")


app = FastAPI(
    title="Face Recognition System API",
    description="Local, CPU-only, embedding-based face recognition (SCRFD + ArcFace ONNX + SQLite).",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    # No cookies/session credentials are used (auth is the X-API-Key header),
    # so credentials stay False -- this also avoids the browser-enforced
    # conflict between a wildcard origin ("*") and allow_credentials=True.
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(persons.router)
app.include_router(recognize.router)

if WEB_DIR.exists():
    app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")
