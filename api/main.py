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

from app.college.envfile import load_env_file

load_env_file()  # before anything reads the environment

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from api.deps import AppState
from api.routers import admin, attendance, auth, dashboard, face, health, leaves, notifications, people, persons, recognize
from app import config
from app.college.attendance import get_location, get_settings, purge_pings
from app.college.core import AppError, RateLimiter
from app.college.database import database_url, make_engine, make_session_factory, run_migrations
from app.college.face import FaceService
from app.college.mailer import Mailer
from app.college.push import Notifier
from app.face.detector import FaceDetector
from app.face.embedder import FaceEmbedder
from app.face.recognition import RecognitionEngine
from app.logging_setup import configure_logging

logger = logging.getLogger(__name__)

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    config.ensure_directories()
    run_migrations()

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

    db_engine = make_engine(database_url())
    app.state.sessions = make_session_factory(db_engine)
    app.state.faces = FaceService(detector, embedder, engine)
    app.state.limiter = RateLimiter()
    app.state.mailer = Mailer(app.state.sessions)
    app.state.notifier = Notifier(app.state.sessions)
    with app.state.sessions() as session:
        get_location(session)
        app.state.faces.purge_expired(session, get_settings(session).face_retention_days)
        purge_pings(session, get_settings(session).attempt_retention_days)
    logger.info("Startup complete. Gallery empty: %s", engine.is_gallery_empty())

    yield

    app.state.mailer.close()
    app.state.notifier.close()
    db_engine.dispose()
    logger.info("Shutting down.")


class StripPathPrefix:
    """Lets the app sit behind a proxy that forwards /<prefix>/... unchanged."""

    def __init__(self, app, prefix: str = ""):
        self.inner = app
        self.prefix = "/" + prefix.strip("/") if prefix.strip("/") else ""

    async def __call__(self, scope, receive, send):
        if self.prefix and scope["type"] in ("http", "websocket"):
            path = scope["path"]
            if path == self.prefix or path.startswith(self.prefix + "/"):
                scope = {**scope, "path": path[len(self.prefix):] or "/"}
                if "raw_path" in scope and scope["raw_path"]:
                    scope["raw_path"] = scope["raw_path"][len(self.prefix.encode()):] or b"/"
        await self.inner(scope, receive, send)


app = FastAPI(
    title="College Face Attendance API",
    description="Local, CPU-only, embedding-based face recognition (SCRFD + ArcFace ONNX + SQLite).",
    version="1.0.0",
    lifespan=lifespan,
    # Set when a proxy publishes the app under a path (see README, IIS). Requests
    # with or without the prefix are both served.
    root_path=os.environ.get("FRS_PATH_PREFIX", "").strip().rstrip("/"),
)

app.add_middleware(StripPathPrefix, prefix=os.environ.get("FRS_PATH_PREFIX", ""))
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



@app.exception_handler(AppError)
async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
    return JSONResponse({"detail": exc.message, "code": exc.code, **exc.extra}, status_code=exc.status)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(self), geolocation=(self), microphone=()")
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


app.include_router(health.router)
app.include_router(persons.router)
app.include_router(recognize.router)
for college_router in (auth.router, *people.routers, face.router, attendance.router, dashboard.router, admin.router, leaves.router, notifications.router):
    app.include_router(college_router)

if FRONTEND_DIR.exists():
    # Built React app: real files are served as-is, every other path returns
    # index.html so client-side routes survive a page reload.
    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise AppError(404, "NOT_FOUND", "Unknown API route.")
        candidate = (FRONTEND_DIR / path).resolve()
        if path and candidate.is_file() and FRONTEND_DIR.resolve() in candidate.parents:
            headers = {"Cache-Control": "public, max-age=31536000, immutable"} if path.startswith("assets/") else None
            return FileResponse(candidate, headers=headers)
        return FileResponse(FRONTEND_DIR / "index.html")

elif WEB_DIR.exists():
    app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")

