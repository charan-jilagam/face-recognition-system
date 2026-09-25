"""Tests for app.face.enrollment using stub detector/embedder (no real ONNX models)."""

from __future__ import annotations

import numpy as np
import pytest

from app.database.db import initialize_database
from app.database.models import get_or_create_person
from app.face.detector import DetectedFace
from app.face.embedder import InvalidEmbeddingError
from app.face.enrollment import enroll_single_image
from app.utils.similarity import normalize_embedding

VALID_EMBEDDING = normalize_embedding(np.random.default_rng(0).normal(size=512).astype(np.float32))


class _StubDetector:
    """Returns a preconfigured list of DetectedFace objects for any image."""

    def __init__(self, faces: list[DetectedFace]):
        self._faces = faces

    def detect(self, image_bgr):  # noqa: ARG002 - image content irrelevant for the stub
        return self._faces


class _StubEmbedder:
    """Returns a preconfigured embedding (or raises) regardless of input."""

    def __init__(self, embedding: np.ndarray | None = VALID_EMBEDDING, raises: bool = False):
        self._embedding = embedding
        self._raises = raises

    def embed(self, image_bgr, landmarks_5pt):  # noqa: ARG002
        if self._raises:
            raise InvalidEmbeddingError("stub embedder configured to fail")
        return self._embedding


def _make_face(bbox=(50, 50, 250, 250), det_score=0.95) -> DetectedFace:
    return DetectedFace(bbox_xyxy=bbox, det_score=det_score, landmarks=np.zeros((5, 2), dtype=np.float32))


@pytest.fixture()
def db_path(tmp_path):
    path = tmp_path / "test_face_database.sqlite3"
    initialize_database(path)
    return path


@pytest.fixture()
def sample_image_path(tmp_path):
    import cv2

    rng = np.random.default_rng(1)
    image = rng.integers(0, 255, size=(300, 300, 3), dtype=np.uint8)
    path = tmp_path / "front.jpg"
    cv2.imwrite(str(path), image)
    return path


def test_enroll_single_image_success(db_path, sample_image_path):
    person = get_or_create_person("EMP001", "Charan", db_path=db_path)
    detector = _StubDetector([_make_face()])
    embedder = _StubEmbedder()

    result = enroll_single_image(detector, embedder, person.id, sample_image_path, db_path=db_path)

    assert result.status == "SUCCESS"
    assert result.face_detected is True
    assert result.embedding_generated is True
    assert result.angle == "front"  # derived from filename "front.jpg"


def test_enroll_single_image_no_face_rejected(db_path, sample_image_path):
    person = get_or_create_person("EMP001", "Charan", db_path=db_path)
    detector = _StubDetector([])
    embedder = _StubEmbedder()

    result = enroll_single_image(detector, embedder, person.id, sample_image_path, db_path=db_path)

    assert result.status == "REJECTED"
    assert result.face_detected is False
    assert result.embedding_generated is False


def test_enroll_single_image_multiple_faces_rejected(db_path, sample_image_path):
    person = get_or_create_person("EMP001", "Charan", db_path=db_path)
    detector = _StubDetector([_make_face(), _make_face(bbox=(0, 0, 40, 40))])
    embedder = _StubEmbedder()

    result = enroll_single_image(detector, embedder, person.id, sample_image_path, db_path=db_path)

    assert result.status == "REJECTED"
    assert result.face_detected is True
    assert result.embedding_generated is False
    assert "Multiple faces" in (result.reason or "")


def test_enroll_single_image_low_quality_rejected(db_path, sample_image_path):
    person = get_or_create_person("EMP001", "Charan", db_path=db_path)
    # Tiny bounding box triggers the "face too small" quality check.
    detector = _StubDetector([_make_face(bbox=(0, 0, 10, 10))])
    embedder = _StubEmbedder()

    result = enroll_single_image(detector, embedder, person.id, sample_image_path, db_path=db_path)

    assert result.status == "REJECTED"
    assert result.embedding_generated is False


def test_enroll_single_image_missing_file_errors(db_path, tmp_path):
    person = get_or_create_person("EMP001", "Charan", db_path=db_path)
    detector = _StubDetector([_make_face()])
    embedder = _StubEmbedder()

    result = enroll_single_image(detector, embedder, person.id, tmp_path / "nope.jpg", db_path=db_path)

    assert result.status == "ERROR"
    assert result.face_detected is False


def test_enroll_single_image_invalid_embedding_rejected(db_path, sample_image_path):
    person = get_or_create_person("EMP001", "Charan", db_path=db_path)
    detector = _StubDetector([_make_face()])
    embedder = _StubEmbedder(raises=True)  # simulates alignment/inference producing a bad embedding

    result = enroll_single_image(detector, embedder, person.id, sample_image_path, db_path=db_path)

    assert result.status == "REJECTED"
    assert result.embedding_generated is False
