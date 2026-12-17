"""Enrollment pipeline: image(s) -> quality-checked, embedded, stored faces.

Pipeline per image:
    load image -> detect faces -> require exactly one face -> quality check
    -> extract/normalize ArcFace embedding -> store in SQLite (with angle
    metadata derived from the filename).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np

from app.database.models import Person, get_or_create_person, insert_embedding
from app.face.detector import FaceDetector
from app.face.embedder import FaceEmbedder, InvalidEmbeddingError
from app.utils.image_utils import (
    ImageLoadError,
    angle_label_from_filename,
    check_face_quality,
    load_image,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EnrollmentResult:
    image_path: str
    angle: str
    face_detected: bool
    embedding_generated: bool
    status: str  # "SUCCESS" | "REJECTED" | "ERROR"
    reason: Optional[str] = None


@dataclass(frozen=True)
class FaceAnalysis:
    """Outcome of detect -> single-face check -> quality gate -> embed."""

    embedding: Optional[np.ndarray]
    face_detected: bool
    status: str  # "SUCCESS" | "REJECTED" | "ERROR"
    reason: Optional[str] = None
    face_count: int = 0


def analyze_face_image(detector: FaceDetector, embedder: FaceEmbedder, image: np.ndarray) -> FaceAnalysis:
    """Run the enrollment pipeline on an image in memory, without storing anything."""
    try:
        detections = detector.detect(image)
    except Exception as exc:  # noqa: BLE001 - model init/runtime failures
        return FaceAnalysis(None, False, "ERROR", f"Detection failure: {exc}")

    if len(detections) == 0:
        return FaceAnalysis(None, False, "REJECTED", "No face detected.")
    if len(detections) > 1:
        reason = f"Multiple faces detected ({len(detections)}); exactly one is required."
        return FaceAnalysis(None, True, "REJECTED", reason, len(detections))

    face = detections[0]
    quality = check_face_quality(image, face.bbox_xyxy, face.det_score)
    if not quality.passed:
        return FaceAnalysis(None, True, "REJECTED", "; ".join(quality.reasons), 1)

    try:
        embedding = embedder.embed(image, face.landmarks)
    except InvalidEmbeddingError as exc:
        return FaceAnalysis(None, True, "REJECTED", str(exc), 1)
    return FaceAnalysis(embedding, True, "SUCCESS", None, 1)


def enroll_single_image(
    detector: FaceDetector,
    embedder: FaceEmbedder,
    person_id: int,
    image_path: Path,
    angle: Optional[str] = None,
    db_path: Optional[Path | str] = None,
) -> EnrollmentResult:
    """Process and store a single enrollment image. Never raises for
    expected/user-facing failure modes (bad image, no/multiple faces, low
    quality) -- those are reported via the returned EnrollmentResult so a
    batch enrollment run can continue past individual bad images.
    """
    angle_label = angle or angle_label_from_filename(image_path.name)

    try:
        image = load_image(image_path)
    except ImageLoadError as exc:
        logger.warning("Enrollment REJECTED for %s: %s", image_path, exc)
        return EnrollmentResult(
            image_path=str(image_path),
            angle=angle_label,
            face_detected=False,
            embedding_generated=False,
            status="ERROR",
            reason=str(exc),
        )

    analysis = analyze_face_image(detector, embedder, image)
    if analysis.embedding is None:
        log = logger.error if analysis.status == "ERROR" else logger.warning
        log("Enrollment %s for %s: %s", analysis.status, image_path, analysis.reason)
        return EnrollmentResult(
            image_path=str(image_path),
            angle=angle_label,
            face_detected=analysis.face_detected,
            embedding_generated=False,
            status=analysis.status,
            reason=analysis.reason,
        )
    embedding = analysis.embedding

    try:
        insert_embedding(
            person_id=person_id,
            angle=angle_label,
            embedding=embedding,
            image_path=str(image_path),
            db_path=db_path,
        )
    except Exception as exc:  # noqa: BLE001
        logger.error("Failed to store embedding for %s: %s", image_path, exc)
        return EnrollmentResult(
            image_path=str(image_path),
            angle=angle_label,
            face_detected=True,
            embedding_generated=True,
            status="ERROR",
            reason=f"Database error: {exc}",
        )

    logger.info("Enrollment SUCCESS for %s (angle=%s)", image_path, angle_label)
    return EnrollmentResult(
        image_path=str(image_path),
        angle=angle_label,
        face_detected=True,
        embedding_generated=True,
        status="SUCCESS",
        reason=None,
    )


def enroll_person_from_directory(
    detector: FaceDetector,
    embedder: FaceEmbedder,
    person_code: str,
    name: str,
    images_dir: Path,
    db_path: Optional[Path | str] = None,
) -> tuple[Person, list[EnrollmentResult]]:
    """Enroll every valid image in a directory for one person.

    Raises:
        FileNotFoundError: If images_dir does not exist or has no image files.
    """
    if not images_dir.exists() or not images_dir.is_dir():
        raise FileNotFoundError(f"Enrollment image directory not found: {images_dir}")

    supported_extensions = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
    image_paths = sorted(
        p for p in images_dir.iterdir() if p.is_file() and p.suffix.lower() in supported_extensions
    )
    if not image_paths:
        raise FileNotFoundError(f"No supported image files found in: {images_dir}")

    person = get_or_create_person(person_code=person_code, name=name, db_path=db_path)
    logger.info(
        "Enrolling person '%s' (%s) from %d image(s) in %s",
        person.name,
        person.person_code,
        len(image_paths),
        images_dir,
    )

    results = [
        enroll_single_image(detector, embedder, person.id, image_path, db_path=db_path)
        for image_path in image_paths
    ]
    return person, results
