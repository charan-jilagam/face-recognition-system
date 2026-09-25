#!/usr/bin/env python
"""Recognize faces in a single static image.

Usage:
    python scripts/recognize_image.py --image path/to/photo.jpg
    python scripts/recognize_image.py --image photo.jpg --threshold 0.45 --save-output annotated.jpg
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
from app.utils.image_utils import ImageLoadError, draw_recognition_result, load_image  # noqa: E402

logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Recognize faces in a single image file.")
    parser.add_argument("--image", required=True, help="Path to the image file")
    parser.add_argument(
        "--threshold", type=float, default=config.RECOGNITION_THRESHOLD, help="Cosine similarity threshold"
    )
    parser.add_argument(
        "--aggregation", choices=["max", "average"], default=config.AGGREGATION_METHOD
    )
    parser.add_argument(
        "--save-output", dest="save_output", default=None, help="Optional path to save the annotated image"
    )
    return parser.parse_args()


def main() -> int:
    configure_logging()
    args = parse_args()

    try:
        image = load_image(args.image)
    except ImageLoadError as exc:
        logger.error("%s", exc)
        print(f"ERROR: {exc}")
        return 1

    try:
        engine = build_recognition_engine(threshold=args.threshold, aggregation=args.aggregation)
    except ModelInitializationError as exc:
        logger.error("%s", exc)
        print(f"ERROR: Failed to initialize the face recognition model.\n{exc}")
        return 1

    if engine.is_gallery_empty():
        print("WARNING: No one is enrolled yet. Every face will show as UNKNOWN.")

    try:
        outcomes = engine.recognize_frame(image)
    except EmptyGalleryError:
        outcomes = []

    if not outcomes:
        print("No faces detected in the image.")
        return 0

    for i, outcome in enumerate(outcomes, start=1):
        print(f"--- Face {i} ---")
        print(f"Label: {outcome.match.display_label}")
        print(f"Similarity: {outcome.match.similarity:.4f}")
        print(f"BBox: {outcome.detected_face.bbox_xyxy}")
        print(f"Detection confidence: {outcome.detected_face.det_score:.4f}")
        draw_recognition_result(
            image,
            outcome.detected_face.bbox_xyxy,
            outcome.match.display_label,
            outcome.match.similarity,
            outcome.match.is_known,
        )

    if args.save_output:
        out_path = Path(args.save_output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(out_path), image)
        print(f"\nAnnotated image saved to: {out_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
