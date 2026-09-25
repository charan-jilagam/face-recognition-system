"""Tests for app.utils.similarity."""

from __future__ import annotations

import numpy as np
import pytest

from app.utils.similarity import (
    average_embeddings,
    cosine_similarity,
    deserialize_embedding,
    normalize_embedding,
    serialize_embedding,
)


def test_normalize_embedding_unit_norm():
    vec = np.array([3.0, 4.0], dtype=np.float32)
    normalized = normalize_embedding(vec)
    assert pytest.approx(1.0, abs=1e-6) == float(np.linalg.norm(normalized))


def test_normalize_embedding_rejects_zero_vector():
    with pytest.raises(ValueError):
        normalize_embedding(np.zeros(4, dtype=np.float32))


def test_normalize_embedding_rejects_empty():
    with pytest.raises(ValueError):
        normalize_embedding(np.array([], dtype=np.float32))


def test_cosine_similarity_identical_vectors_is_one():
    vec = np.random.default_rng(0).normal(size=512).astype(np.float32)
    assert pytest.approx(1.0, abs=1e-5) == cosine_similarity(vec, vec)


def test_cosine_similarity_orthogonal_vectors_is_zero():
    a = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    b = np.array([0.0, 1.0, 0.0], dtype=np.float32)
    assert pytest.approx(0.0, abs=1e-6) == cosine_similarity(a, b)


def test_cosine_similarity_opposite_vectors_is_minus_one():
    a = np.array([1.0, 2.0, 3.0], dtype=np.float32)
    b = -a
    assert pytest.approx(-1.0, abs=1e-6) == cosine_similarity(a, b)


def test_cosine_similarity_shape_mismatch_raises():
    a = np.zeros(4, dtype=np.float32)
    b = np.zeros(8, dtype=np.float32)
    with pytest.raises(ValueError):
        cosine_similarity(a, b)


def test_cosine_similarity_result_is_bounded():
    rng = np.random.default_rng(42)
    for _ in range(20):
        a = rng.normal(size=512).astype(np.float32)
        b = rng.normal(size=512).astype(np.float32)
        sim = cosine_similarity(a, b)
        assert -1.0 <= sim <= 1.0


def test_serialize_deserialize_roundtrip():
    original = np.random.default_rng(1).normal(size=512).astype(np.float32)
    blob = serialize_embedding(original)
    restored = deserialize_embedding(blob)
    np.testing.assert_array_almost_equal(original, restored, decimal=6)


def test_deserialize_rejects_empty_blob():
    with pytest.raises(ValueError):
        deserialize_embedding(b"")


def test_average_embeddings_returns_unit_norm():
    rng = np.random.default_rng(2)
    vectors = [normalize_embedding(rng.normal(size=128).astype(np.float32)) for _ in range(5)]
    template = average_embeddings(vectors)
    assert pytest.approx(1.0, abs=1e-5) == float(np.linalg.norm(template))


def test_average_embeddings_rejects_empty_list():
    with pytest.raises(ValueError):
        average_embeddings([])


def test_average_embeddings_of_identical_vectors_equals_that_vector():
    vec = normalize_embedding(np.array([1.0, 2.0, 3.0], dtype=np.float32))
    template = average_embeddings([vec, vec, vec])
    np.testing.assert_array_almost_equal(vec, template, decimal=6)
