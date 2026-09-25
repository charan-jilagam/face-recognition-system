"""High-level facade used by the CLI scripts and the Streamlit app.

Keeps scripts/*.py and app/ui/*.py thin: they call into here rather than
wiring up FaceDetector/FaceEmbedder/RecognitionEngine themselves.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from app import config
from app.database.db import initialize_database
from app.face.detector import FaceDetector
from app.face.embedder import FaceEmbedder
from app.face.enrollment import EnrollmentResult, Person, enroll_person_from_directory
from app.face.recognition import RecognitionEngine

logger = logging.getLogger(__name__)


def bootstrap(db_path: Optional[str] = None) -> None:
    """Ensure directories exist and the database schema is initialized.

    Call this once at the start of every entry-point script.
    """
    config.ensure_directories()
    initialize_database(db_path)


def enroll_person(
    person_code: str,
    name: str,
    images_dir: Optional[Path] = None,
    db_path: Optional[str] = None,
    detector: Optional[FaceDetector] = None,
    embedder: Optional[FaceEmbedder] = None,
) -> tuple[Person, list[EnrollmentResult]]:
    """Enroll a person from a directory of images (defaults to data/faces/<code>/)."""
    bootstrap(db_path)
    resolved_dir = images_dir or (config.FACES_DIR / person_code)
    active_detector = detector or FaceDetector()
    active_embedder = embedder or FaceEmbedder()
    return enroll_person_from_directory(
        detector=active_detector,
        embedder=active_embedder,
        person_code=person_code,
        name=name,
        images_dir=resolved_dir,
        db_path=db_path,
    )


def build_recognition_engine(
    db_path: Optional[str] = None,
    threshold: float = config.RECOGNITION_THRESHOLD,
    aggregation: str = config.AGGREGATION_METHOD,
    detector: Optional[FaceDetector] = None,
    embedder: Optional[FaceEmbedder] = None,
) -> RecognitionEngine:
    """Construct a ready-to-use RecognitionEngine (loads models + gallery)."""
    bootstrap(db_path)
    active_detector = detector or FaceDetector()
    active_embedder = embedder or FaceEmbedder()
    return RecognitionEngine(
        detector=active_detector,
        embedder=active_embedder,
        threshold=threshold,
        aggregation=aggregation,
        db_path=db_path,
    )
