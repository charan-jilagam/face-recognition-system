"""Tests for app.face.recognition's threshold/aggregation logic.

These tests avoid loading the real SCRFD/ArcFace ONNX models (slow, needs
network download) by inserting synthetic embeddings directly into the
database and driving RecognitionEngine's matching logic against them.
"""

from __future__ import annotations

import numpy as np
import pytest

from app.database.db import initialize_database
from app.database.models import get_or_create_person, insert_embedding
from app.face.recognition import EmptyGalleryError, RecognitionEngine
from app.utils.similarity import normalize_embedding


class _StubDetector:
    """Detector stand-in; recognition tests call match_embedding() directly
    so the detector is never actually invoked, but RecognitionEngine's
    constructor requires one.
    """


class _StubEmbedder:
    """Embedder stand-in; unused for the same reason as _StubDetector."""


@pytest.fixture()
def db_path(tmp_path):
    path = tmp_path / "test_face_database.sqlite3"
    initialize_database(path)
    return path


def _unit_vector(seed: int, dim: int = 512) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return normalize_embedding(rng.normal(size=dim).astype(np.float32))


def test_match_embedding_raises_on_empty_gallery(db_path):
    engine = RecognitionEngine(detector=_StubDetector(), embedder=_StubEmbedder(), db_path=db_path)
    with pytest.raises(EmptyGalleryError):
        engine.match_embedding(_unit_vector(0))


def test_match_embedding_exact_match_is_known(db_path):
    person = get_or_create_person("EMP001", "Charan", db_path=db_path)
    vec = _unit_vector(1)
    insert_embedding(person.id, "front", vec, "front.jpg", db_path=db_path)

    engine = RecognitionEngine(detector=_StubDetector(), embedder=_StubEmbedder(), threshold=0.5, db_path=db_path)
    result = engine.match_embedding(vec)

    assert result.is_known is True
    assert result.person is not None
    assert result.person.person_code == "EMP001"
    assert result.similarity == pytest.approx(1.0, abs=1e-5)


def test_match_embedding_dissimilar_vector_is_unknown(db_path):
    person = get_or_create_person("EMP001", "Charan", db_path=db_path)
    enrolled = _unit_vector(2)
    insert_embedding(person.id, "front", enrolled, "front.jpg", db_path=db_path)

    # A vector deliberately constructed to be near-orthogonal.
    probe = _unit_vector(999)

    engine = RecognitionEngine(detector=_StubDetector(), embedder=_StubEmbedder(), threshold=0.9, db_path=db_path)
    result = engine.match_embedding(probe)

    assert result.similarity < 0.9
    assert result.is_known is False
    assert result.person is None
    assert result.display_label == "UNKNOWN"


def test_match_embedding_max_aggregation_picks_best_pose(db_path):
    person = get_or_create_person("EMP001", "Charan", db_path=db_path)
    front = _unit_vector(10)
    left_45 = _unit_vector(11)
    insert_embedding(person.id, "front", front, "front.jpg", db_path=db_path)
    insert_embedding(person.id, "left_45", left_45, "left_45.jpg", db_path=db_path)

    engine = RecognitionEngine(detector=_StubDetector(), embedder=_StubEmbedder(), threshold=0.5, aggregation="max", db_path=db_path)
    # Querying with the exact left_45 vector should match near-1.0 via the
    # "max" strategy even though "front" is a very different vector.
    result = engine.match_embedding(left_45)

    assert result.is_known is True
    assert result.best_angle == "left_45"
    assert result.similarity == pytest.approx(1.0, abs=1e-5)


def test_match_embedding_average_aggregation_uses_template(db_path):
    person = get_or_create_person("EMP001", "Charan", db_path=db_path)
    vec = _unit_vector(20)
    # Insert the same vector twice; the averaged template should equal it.
    insert_embedding(person.id, "front", vec, "front.jpg", db_path=db_path)
    insert_embedding(person.id, "front", vec, "front2.jpg", db_path=db_path)

    engine = RecognitionEngine(
        detector=_StubDetector(), embedder=_StubEmbedder(), threshold=0.5, aggregation="average", db_path=db_path
    )
    result = engine.match_embedding(vec)

    assert result.is_known is True
    assert result.similarity == pytest.approx(1.0, abs=1e-5)


def test_threshold_boundary_behaviour(db_path):
    person = get_or_create_person("EMP001", "Charan", db_path=db_path)
    vec = _unit_vector(30)
    insert_embedding(person.id, "front", vec, "front.jpg", db_path=db_path)

    # Slightly perturb the probe so similarity is high but not exactly 1.0.
    rng = np.random.default_rng(31)
    noise = rng.normal(scale=0.05, size=vec.shape).astype(np.float32)
    probe = normalize_embedding(vec + noise)

    engine_strict = RecognitionEngine(detector=_StubDetector(), embedder=_StubEmbedder(), threshold=0.999, db_path=db_path)
    result_strict = engine_strict.match_embedding(probe)
    assert result_strict.is_known is False

    engine_lenient = RecognitionEngine(detector=_StubDetector(), embedder=_StubEmbedder(), threshold=0.5, db_path=db_path)
    result_lenient = engine_lenient.match_embedding(probe)
    assert result_lenient.is_known is True


def test_refresh_gallery_picks_up_new_enrollments(db_path):
    engine = RecognitionEngine(detector=_StubDetector(), embedder=_StubEmbedder(), db_path=db_path)
    assert engine.is_gallery_empty() is True

    person = get_or_create_person("EMP001", "Charan", db_path=db_path)
    insert_embedding(person.id, "front", _unit_vector(40), "front.jpg", db_path=db_path)

    assert engine.is_gallery_empty() is True  # stale until refreshed
    engine.refresh_gallery()
    assert engine.is_gallery_empty() is False
