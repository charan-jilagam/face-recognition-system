"""Embedding math: normalization, serialization, and cosine similarity."""

from __future__ import annotations

import numpy as np

EMBEDDING_DTYPE = np.float32


def normalize_embedding(embedding: np.ndarray) -> np.ndarray:
    """L2-normalize an embedding vector.

    Raises:
        ValueError: If the embedding is empty or has zero norm (degenerate).
    """
    if embedding is None or embedding.size == 0:
        raise ValueError("Cannot normalize an empty embedding.")
    vec = embedding.astype(EMBEDDING_DTYPE, copy=False)
    norm = np.linalg.norm(vec)
    if norm == 0.0 or not np.isfinite(norm):
        raise ValueError("Cannot normalize an embedding with zero/non-finite norm.")
    return vec / norm


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Cosine similarity between two vectors, in [-1, 1].

    Embeddings stored in the database are already L2-normalized at
    enrollment time, so in the hot path this reduces to a dot product.
    This function re-normalizes defensively so it is also correct for
    arbitrary, non-pre-normalized vectors (e.g. in unit tests).

    Raises:
        ValueError: If either vector is empty, mismatched in shape, or
            degenerate (zero norm).
    """
    if a is None or b is None or a.size == 0 or b.size == 0:
        raise ValueError("Cannot compute cosine similarity on empty embeddings.")
    if a.shape != b.shape:
        raise ValueError(f"Embedding shape mismatch: {a.shape} vs {b.shape}")

    a_norm = normalize_embedding(a)
    b_norm = normalize_embedding(b)
    similarity = float(np.dot(a_norm, b_norm))
    # Guard against floating point drift slightly outside [-1, 1].
    return max(-1.0, min(1.0, similarity))


def serialize_embedding(embedding: np.ndarray) -> bytes:
    """Serialize a float32 numpy embedding to raw bytes for SQLite BLOB storage."""
    return np.ascontiguousarray(embedding, dtype=EMBEDDING_DTYPE).tobytes()


def deserialize_embedding(blob: bytes) -> np.ndarray:
    """Deserialize raw bytes from SQLite back into a float32 numpy embedding.

    Raises:
        ValueError: If the blob is empty or not a valid float32 buffer.
    """
    if not blob:
        raise ValueError("Cannot deserialize an empty embedding blob.")
    try:
        return np.frombuffer(blob, dtype=EMBEDDING_DTYPE).copy()
    except ValueError as exc:
        raise ValueError(f"Corrupt embedding blob: {exc}") from exc


def average_embeddings(embeddings: list[np.ndarray]) -> np.ndarray:
    """Average a list of embeddings into a single re-normalized template vector.

    This implements the alternative "average template" aggregation strategy
    described in app.config.AGGREGATION_METHOD. Kept here so both the
    enrollment and recognition modules can reuse it.

    Raises:
        ValueError: If the list is empty.
    """
    if not embeddings:
        raise ValueError("Cannot average an empty list of embeddings.")
    stacked = np.stack([e.astype(EMBEDDING_DTYPE, copy=False) for e in embeddings], axis=0)
    mean_vec = stacked.mean(axis=0)
    return normalize_embedding(mean_vec)
