#!/usr/bin/env python
"""Live webcam face recognition.

Usage:
    python scripts/recognize_camera.py
    python scripts/recognize_camera.py --threshold 0.45
    python scripts/recognize_camera.py --camera 1 --aggregation average

Press 'q' or Esc to quit the preview window.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import cv2  # noqa: E402

from app import config  # noqa: E402
from app.face.detector import ModelInitializationError  # noqa: E402
from app.face.recognition import EmptyGalleryError  # noqa: E402
from app.logging_setup import configure_logging  # noqa: E402
from app.main import build_recognition_engine  # noqa: E402
from app.utils.image_utils import draw_recognition_result  # noqa: E402

logger = logging.getLogger(__name__)


class CameraUnavailableError(RuntimeError):
    """Raised when the requested webcam device cannot be opened."""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Recognize faces from a live webcam feed.")
    parser.add_argument("--camera", type=int, default=config.WEBCAM_DEVICE_INDEX, help="Webcam device index")
    parser.add_argument(
        "--threshold",
        type=float,
        default=config.RECOGNITION_THRESHOLD,
        help="Cosine similarity threshold for a match (default from config.py)",
    )
    parser.add_argument(
        "--aggregation",
        choices=["max", "average"],
        default=config.AGGREGATION_METHOD,
        help="How to combine multiple embeddings per person",
    )
    return parser.parse_args()


def main() -> int:
    configure_logging()
    args = parse_args()

    try:
        engine = build_recognition_engine(threshold=args.threshold, aggregation=args.aggregation)
    except ModelInitializationError as exc:
        logger.error("%s", exc)
        print(f"ERROR: Failed to initialize the face recognition model.\n{exc}")
        return 1

    if engine.is_gallery_empty():
        print(
            "WARNING: No one is enrolled yet. Every face will show as UNKNOWN.\n"
            "Run 'python scripts/enroll_person.py' first."
        )

    cap = cv2.VideoCapture(args.camera)
    if not cap.isOpened():
        logger.error("Could not open webcam device index %d", args.camera)
        print(
            f"ERROR: Could not open webcam (device index {args.camera}).\n"
            "Check that a camera is connected, not in use by another app, "
            "and that OS camera permissions are granted."
        )
        return 1

    print(f"Webcam opened (device {args.camera}). Threshold={args.threshold:.2f}. Press 'q' to quit.")

    try:
        while True:
            ok, frame = cap.read()
            if not ok or frame is None:
                logger.error("Failed to read frame from webcam; stopping.")
                print("ERROR: Lost connection to the webcam.")
                break

            try:
                outcomes = engine.recognize_frame(frame)
            except EmptyGalleryError:
                outcomes = []

            for outcome in outcomes:
                draw_recognition_result(
                    frame,
                    outcome.detected_face.bbox_xyxy,
                    outcome.match.display_label,
                    outcome.match.similarity,
                    outcome.match.is_known,
                )
                if outcome.match.is_known:
                    print(f"{outcome.match.display_label}\nSimilarity: {outcome.match.similarity:.2f}")
                else:
                    print(f"UNKNOWN\nSimilarity: {outcome.match.similarity:.2f}")

            cv2.imshow(config.DISPLAY_WINDOW_NAME, frame)
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27):  # 'q' or Esc
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
