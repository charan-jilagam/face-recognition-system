"""Image I/O and basic face-quality heuristics.

These checks are intentionally simple (per the project requirements:
"Do not overcomplicate this initially"). They catch the common enrollment
failure modes -- tiny faces, blur, very dark/bright shots -- without
building a full image-quality-assessment model.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from app import config

logger = logging.getLogger(__name__)


class ImageLoadError(RuntimeError):
    """Raised when an image file cannot be read/decoded."""


@dataclass(frozen=True)
class QualityCheckResult:
    passed: bool
    reasons: list[str]  # human-readable reasons for failure (empty if passed)


def load_image(image_path: Path | str) -> np.ndarray:
    """Load an image from disk as a BGR numpy array (OpenCV convention).

    Raises:
        ImageLoadError: If the file does not exist or cannot be decoded.
    """
    path = Path(image_path)
    if not path.exists():
        raise ImageLoadError(f"Image file does not exist: {path}")

    image = cv2.imread(str(path))
    if image is None:
        raise ImageLoadError(
            f"Failed to decode image (unsupported/corrupt file?): {path}"
        )
    return image


def compute_blur_variance(gray_face_crop: np.ndarray) -> float:
    """Laplacian variance as a sharpness proxy. Higher = sharper."""
    return float(cv2.Laplacian(gray_face_crop, cv2.CV_64F).var())


def compute_mean_brightness(gray_face_crop: np.ndarray) -> float:
    return float(np.mean(gray_face_crop))


def check_face_quality(
    frame_bgr: np.ndarray,
    bbox_xyxy: tuple[int, int, int, int],
    detection_score: float,
) -> QualityCheckResult:
    """Run basic quality checks on a detected face region.

    Args:
        frame_bgr: The full original image/frame the face was detected in.
        bbox_xyxy: (x1, y1, x2, y2) bounding box of the detected face.
        detection_score: Detector confidence score for this face.

    Returns:
        QualityCheckResult with pass/fail and reasons.
    """
    reasons: list[str] = []
    x1, y1, x2, y2 = bbox_xyxy
    width, height = max(0, x2 - x1), max(0, y2 - y1)

    if detection_score < config.DETECTION_CONFIDENCE_THRESHOLD:
        reasons.append(
            f"low detection confidence ({detection_score:.2f} < "
            f"{config.DETECTION_CONFIDENCE_THRESHOLD:.2f})"
        )

    if width < config.MIN_FACE_SIZE_PX or height < config.MIN_FACE_SIZE_PX:
        reasons.append(
            f"face too small ({width}x{height}px < {config.MIN_FACE_SIZE_PX}px)"
        )

    # Clip the crop to the frame in case the bbox slightly overruns edges.
    h, w = frame_bgr.shape[:2]
    cx1, cy1 = max(0, x1), max(0, y1)
    cx2, cy2 = min(w, x2), min(h, y2)

    if cx2 <= cx1 or cy2 <= cy1:
        reasons.append("invalid/degenerate face bounding box")
        return QualityCheckResult(passed=False, reasons=reasons)

    face_crop = frame_bgr[cy1:cy2, cx1:cx2]
    gray = cv2.cvtColor(face_crop, cv2.COLOR_BGR2GRAY)

    blur_var = compute_blur_variance(gray)
    if blur_var < config.BLUR_VARIANCE_THRESHOLD:
        reasons.append(
            f"image too blurry (sharpness {blur_var:.1f} < "
            f"{config.BLUR_VARIANCE_THRESHOLD:.1f})"
        )

    brightness = compute_mean_brightness(gray)
    if brightness < config.MIN_MEAN_BRIGHTNESS:
        reasons.append(f"image too dark (brightness {brightness:.1f})")
    elif brightness > config.MAX_MEAN_BRIGHTNESS:
        reasons.append(f"image too bright (brightness {brightness:.1f})")

    return QualityCheckResult(passed=(len(reasons) == 0), reasons=reasons)


def angle_label_from_filename(filename: str) -> str:
    """Map an enrollment image filename (e.g. 'left_45.jpg') to an angle label.

    Falls back to `config.DEFAULT_ANGLE_LABEL` if the stem does not match a
    known label. This is purely descriptive metadata -- see app/config.py.
    """
    stem = Path(filename).stem.lower()
    if stem in config.KNOWN_ANGLE_LABELS:
        return stem
    return config.DEFAULT_ANGLE_LABEL


def draw_recognition_result(
    frame_bgr: np.ndarray,
    bbox_xyxy: tuple[int, int, int, int],
    label: str,
    similarity: float,
    is_known: bool,
) -> None:
    """Draw a bounding box and name/similarity label onto a frame in-place."""
    x1, y1, x2, y2 = bbox_xyxy
    color = config.BOX_COLOR_KNOWN if is_known else config.BOX_COLOR_UNKNOWN
    cv2.rectangle(frame_bgr, (x1, y1), (x2, y2), color, config.BOX_THICKNESS)

    text = f"{label}  sim={similarity:.2f}"
    text_y = max(0, y1 - 10)
    cv2.putText(
        frame_bgr,
        text,
        (x1, text_y),
        cv2.FONT_HERSHEY_SIMPLEX,
        config.FONT_SCALE,
        color,
        2,
        cv2.LINE_AA,
    )
