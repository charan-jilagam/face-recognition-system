"""Central configuration for the face recognition system.

All tunable parameters live here so behaviour can be changed without
touching application logic. Paths are resolved relative to the project
root using pathlib so the system has no hard-coded absolute paths and
works on both Windows and Ubuntu.
"""

from __future__ import annotations

import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Project layout
# ---------------------------------------------------------------------------

PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent

DATA_DIR: Path = PROJECT_ROOT / "data"
FACES_DIR: Path = DATA_DIR / "faces"
DATABASE_PATH: Path = DATA_DIR / "face_database.sqlite3"

MODELS_DIR: Path = PROJECT_ROOT / "models"

LOGS_DIR: Path = PROJECT_ROOT / "logs"

# ---------------------------------------------------------------------------
# ONNX model configuration (ONNX Runtime, no insightface package)
# ---------------------------------------------------------------------------
#
# Model files are NOT auto-downloaded. Obtain them by downloading the
# official InsightFace "buffalo_l" pack and extracting two files from it:
#
#   https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip
#
# From the extracted zip, copy:
#   det_10g.onnx    -> models/detection/scrfd/det_10g.onnx
#   w600k_r50.onnx  -> models/recognition/arcface/w600k_r50.onnx
#
# See README.md "First model initialization" for full instructions.

DETECTION_MODEL_DIR: Path = MODELS_DIR / "detection" / "scrfd"
DETECTION_MODEL_PATH: Path = DETECTION_MODEL_DIR / "det_10g.onnx"

RECOGNITION_MODEL_DIR: Path = MODELS_DIR / "recognition" / "arcface"
RECOGNITION_MODEL_PATH: Path = RECOGNITION_MODEL_DIR / "w600k_r50.onnx"

# CPU-only execution. Do not set this to a CUDA/GPU provider.
ONNX_PROVIDERS: list[str] = ["CPUExecutionProvider"]

# --- SCRFD detector (det_10g.onnx) ---
# Input is dynamic HxW; 640x640 is the standard SCRFD operating resolution.
DETECTOR_INPUT_SIZE: tuple[int, int] = (640, 640)  # (width, height)
# SCRFD preprocessing: (pixel - mean) / std, on an RGB image.
SCRFD_INPUT_MEAN: float = 127.5
SCRFD_INPUT_STD: float = 128.0
# Feature pyramid strides + anchors-per-location used by the 10G/kps variant
# (fixed by how the model was trained/exported; not user-tunable).
SCRFD_FEATURE_STRIDES: list[int] = [8, 16, 32]
SCRFD_NUM_ANCHORS: int = 2
# Minimum detector confidence to accept a detected face at all.
DETECTION_CONFIDENCE_THRESHOLD: float = 0.5
# IoU threshold for non-maximum suppression across raw detections.
DETECTION_NMS_THRESHOLD: float = 0.4

# --- ArcFace recognizer (w600k_r50.onnx) ---
RECOGNITION_INPUT_SIZE: tuple[int, int] = (112, 112)  # (width, height)
# ArcFace preprocessing: (pixel - mean) / std, on an RGB image.
ARCFACE_INPUT_MEAN: float = 127.5
ARCFACE_INPUT_STD: float = 127.5
ARCFACE_EMBEDDING_DIM: int = 512

# Standard ArcFace 5-point reference landmarks for 112x112 alignment
# (left eye, right eye, nose tip, left mouth corner, right mouth corner).
# This is the fixed template the model was trained against; it is not
# user-tunable and is identical across ArcFace-family models.
ARCFACE_REFERENCE_LANDMARKS_112: list[list[float]] = [
    [38.2946, 51.6963],
    [73.5318, 51.5014],
    [56.0252, 71.7366],
    [41.5493, 92.3655],
    [70.7299, 92.2041],
]

# ---------------------------------------------------------------------------
# API (FastAPI backend for web/mobile clients)
# ---------------------------------------------------------------------------
#
# Optional API key check on /api/* routes (except /api/health). Empty string
# disables the check -- fine for local development, but set this via the
# FRS_API_KEY environment variable before exposing the API beyond localhost.
API_KEY: str = os.environ.get("FRS_API_KEY", "")

# CORS origins allowed to call the API from a browser. "*" is convenient for
# local development; restrict this to your actual web app's origin(s) in
# any real deployment.
CORS_ORIGINS: list[str] = os.environ.get("FRS_CORS_ORIGINS", "*").split(",")

# ---------------------------------------------------------------------------
# Recognition / matching configuration
# ---------------------------------------------------------------------------

# Cosine similarity threshold above which a match is accepted.
# IMPORTANT: 0.50 is a reasonable *starting point* for ArcFace embeddings
# but is NOT guaranteed to be correct for your population/camera/lighting.
# See README.md "Threshold calibration" for how to pick this properly using
# validation data (an ROC / far-frr analysis over genuine vs impostor pairs).
RECOGNITION_THRESHOLD: float = 0.50

# Aggregation strategy when a person has multiple enrollment embeddings.
# "max"     -> compare against every stored embedding, take the best score
#              (default; robust to pose variation, recommended to start).
# "average" -> average all embeddings for a person into one template vector
#              (re-normalized), then compare once per person. Faster at
#              query time and can be more stable once you have many
#              enrollment images, but can blur out useful pose diversity
#              if angles are very different. See app/face/recognition.py.
AGGREGATION_METHOD: str = "max"  # "max" | "average"

# ---------------------------------------------------------------------------
# Face quality checks (enrollment-time gatekeeping)
# ---------------------------------------------------------------------------

# Minimum face bounding-box side length (pixels) in the *original* image.
MIN_FACE_SIZE_PX: int = 80

# Laplacian-variance blur threshold. Below this the image is considered
# too blurry to enroll reliably. Kept low/permissive on purpose: this only
# catches genuinely unusable (near-zero-detail) images, not normal
# handheld-camera softness. Raise it later if you actually see blurry
# enrollments causing bad matches -- don't raise it preemptively.
BLUR_VARIANCE_THRESHOLD: float = 15.0

# Mean pixel intensity (0-255) bounds for rejecting very dark/bright images.
MIN_MEAN_BRIGHTNESS: float = 40.0
MAX_MEAN_BRIGHTNESS: float = 215.0

# ---------------------------------------------------------------------------
# Enrollment angle metadata
# ---------------------------------------------------------------------------

# Recognized filename stems -> angle labels. This is metadata only; it is
# NEVER used to decide identity (identity always comes from embedding
# similarity), only stored so you know which pose each embedding covers.
KNOWN_ANGLE_LABELS: list[str] = [
    "front",
    "left_30",
    "right_30",
    "left_45",
    "right_45",
    "left_profile",
    "right_profile",
]

DEFAULT_ANGLE_LABEL: str = "unspecified"

# ---------------------------------------------------------------------------
# Webcam / recognition UI
# ---------------------------------------------------------------------------

WEBCAM_DEVICE_INDEX: int = 0
DISPLAY_WINDOW_NAME: str = "Face Recognition"
BOX_COLOR_KNOWN: tuple[int, int, int] = (0, 200, 0)     # BGR green
BOX_COLOR_UNKNOWN: tuple[int, int, int] = (0, 0, 220)   # BGR red
BOX_THICKNESS: int = 2
FONT_SCALE: float = 0.6

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

LOG_LEVEL: str = "INFO"
LOG_FORMAT: str = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
LOG_TO_FILE: bool = True
LOG_FILE_PATH: Path = LOGS_DIR / "face_recognition_system.log"


def ensure_directories() -> None:
    """Create all required directories if they do not already exist."""
    for directory in (DATA_DIR, FACES_DIR, MODELS_DIR, LOGS_DIR):
        directory.mkdir(parents=True, exist_ok=True)