"""Face alignment + ArcFace embedding, run directly through ONNX Runtime.

Pipeline: detected 5-point landmarks -> similarity-transform alignment to
a canonical 112x112 pose (Umeyama's method) -> ArcFace ONNX inference ->
L2-normalized 512-d embedding.

ArcFace-family models are trained on faces aligned to a fixed reference
pose; running the raw detector crop through the model without this
alignment step produces poor, inconsistent embeddings. The reference
landmark template below is fixed by how the model was trained (it is not
a tunable parameter) and is the same template `insightface.utils.face_align`
uses internally.
"""

from __future__ import annotations

import logging

import cv2
import numpy as np

from app import config
from app.face.detector import DetectedFace
from app.face.onnx_backend import ModelInitializationError, load_onnx_session
from app.utils.similarity import normalize_embedding

logger = logging.getLogger(__name__)

__all__ = ["FaceEmbedder", "InvalidEmbeddingError", "ModelInitializationError"]

_REFERENCE_LANDMARKS_112 = np.array(config.ARCFACE_REFERENCE_LANDMARKS_112, dtype=np.float64)


class InvalidEmbeddingError(ValueError):
    """Raised when an embedding fails basic sanity checks."""


def _umeyama_similarity_transform(src: np.ndarray, dst: np.ndarray) -> np.ndarray:
    """Estimate the similarity transform (rotation + uniform scale + translation)
    that best maps `src` points onto `dst` points, via Umeyama's method
    (Umeyama, 1991, "Least-Squares Estimation of Transformation Parameters
    Between Two Point Patterns"). This is the standard way ArcFace-family
    models align a face crop to their training pose using 5 landmarks.

    Returns:
        A 3x3 homogeneous transform matrix T; the top 2 rows are the
        2x3 affine matrix usable directly with cv2.warpAffine.
    """
    num_points, dim = src.shape
    src_mean = src.mean(axis=0)
    dst_mean = dst.mean(axis=0)
    src_centered = src - src_mean
    dst_centered = dst - dst_mean

    covariance = (dst_centered.T @ src_centered) / num_points
    u, singular_values, vt = np.linalg.svd(covariance)

    d = np.ones(dim)
    if np.linalg.det(covariance) < 0:
        d[dim - 1] = -1

    rank = np.linalg.matrix_rank(covariance)
    rotation = np.eye(dim)
    if rank == dim - 1:
        if np.linalg.det(u) * np.linalg.det(vt) > 0:
            rotation = u @ vt
        else:
            s = d[dim - 1]
            d[dim - 1] = -1
            rotation = u @ np.diag(d) @ vt
            d[dim - 1] = s
    else:
        rotation = u @ np.diag(d) @ vt

    src_variance = src_centered.var(axis=0).sum()
    scale = 1.0 if src_variance == 0 else (1.0 / src_variance) * (singular_values @ d)

    transform = np.eye(dim + 1)
    transform[:dim, :dim] = rotation * scale
    transform[:dim, dim] = dst_mean - scale * (rotation @ src_mean)
    return transform


def align_face(image_bgr: np.ndarray, landmarks_5pt: np.ndarray) -> np.ndarray:
    """Warp a face to the canonical 112x112 ArcFace pose using 5 landmarks."""
    transform = _umeyama_similarity_transform(landmarks_5pt.astype(np.float64), _REFERENCE_LANDMARKS_112)
    affine_matrix = transform[:2, :]
    output_w, output_h = config.RECOGNITION_INPUT_SIZE
    aligned = cv2.warpAffine(image_bgr, affine_matrix, (output_w, output_h), borderValue=0.0)
    return aligned


class FaceEmbedder:
    """ArcFace face-recognition embedder backed directly by an ONNX Runtime session."""

    def __init__(
        self,
        model_path=config.RECOGNITION_MODEL_PATH,
        providers: list[str] | None = None,
    ) -> None:
        self._model_path = model_path
        self._providers = providers or config.ONNX_PROVIDERS
        self._session = None
        self._input_name: str | None = None
        self._output_name: str | None = None

    def _ensure_loaded(self) -> None:
        if self._session is not None:
            return
        self._session = load_onnx_session(self._model_path, self._providers, "ArcFace recognition model")
        self._input_name = self._session.get_inputs()[0].name
        self._output_name = self._session.get_outputs()[0].name

    def _preprocess(self, aligned_face_bgr: np.ndarray) -> np.ndarray:
        blob = cv2.dnn.blobFromImage(
            aligned_face_bgr,
            1.0 / config.ARCFACE_INPUT_STD,
            config.RECOGNITION_INPUT_SIZE,
            (config.ARCFACE_INPUT_MEAN, config.ARCFACE_INPUT_MEAN, config.ARCFACE_INPUT_MEAN),
            swapRB=True,  # BGR (OpenCV) -> RGB (model expects RGB)
        )
        return blob

    def embed(self, image_bgr: np.ndarray, landmarks_5pt: np.ndarray) -> np.ndarray:
        """Align a face using its landmarks and produce a normalized ArcFace embedding.

        Raises:
            ModelInitializationError: If the model failed to load.
            InvalidEmbeddingError: If the resulting embedding fails sanity checks.
        """
        self._ensure_loaded()
        assert self._session is not None and self._input_name is not None and self._output_name is not None

        aligned = align_face(image_bgr, landmarks_5pt)
        blob = self._preprocess(aligned)
        raw = self._session.run([self._output_name], {self._input_name: blob})[0]
        raw = np.asarray(raw, dtype=np.float32).reshape(-1)

        if raw.shape[0] != config.ARCFACE_EMBEDDING_DIM:
            raise InvalidEmbeddingError(
                f"Unexpected embedding size {raw.shape[0]}; expected {config.ARCFACE_EMBEDDING_DIM}. "
                "Make sure w600k_r50.onnx from the buffalo_l pack was used."
            )
        if not np.all(np.isfinite(raw)):
            raise InvalidEmbeddingError("Embedding contains NaN/Inf values.")

        try:
            return normalize_embedding(raw)
        except ValueError as exc:
            raise InvalidEmbeddingError(f"Failed to normalize embedding: {exc}") from exc

    def embed_detected_face(self, image_bgr: np.ndarray, face: DetectedFace) -> np.ndarray:
        """Convenience wrapper: embed directly from a detector.DetectedFace."""
        return self.embed(image_bgr, face.landmarks)
