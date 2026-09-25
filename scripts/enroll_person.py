#!/usr/bin/env python
"""Enroll a person into the face recognition database.

Usage (interactive):
    python scripts/enroll_person.py

Usage (non-interactive):
    python scripts/enroll_person.py --code EMP001 --name "Charan"
    python scripts/enroll_person.py --code EMP001 --name "Charan" --images-dir /path/to/images

Expects images under data/faces/<person_code>/ by default, e.g.:

    data/faces/EMP001/
        front.jpg
        left_30.jpg
        right_30.jpg
        left_45.jpg
        right_45.jpg
        left_profile.jpg
        right_profile.jpg

Filenames matching a known angle label (see app.config.KNOWN_ANGLE_LABELS)
are tagged with that angle automatically; anything else is stored with
angle="unspecified".
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

# Allow running this script directly (python scripts/enroll_person.py)
# without having installed the package.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config  # noqa: E402
from app.face.detector import ModelInitializationError  # noqa: E402
from app.face.enrollment import EnrollmentResult  # noqa: E402
from app.logging_setup import configure_logging  # noqa: E402
from app.main import enroll_person  # noqa: E402

logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Enroll a person's face(s) into the database.")
    parser.add_argument("--code", dest="person_code", default=None, help="Person ID/code, e.g. EMP001")
    parser.add_argument("--name", dest="name", default=None, help="Person's full name")
    parser.add_argument(
        "--images-dir",
        dest="images_dir",
        default=None,
        help="Directory of enrollment images (default: data/faces/<code>/)",
    )
    return parser.parse_args()


def prompt_if_missing(value: str | None, prompt_text: str) -> str:
    while not value:
        value = input(prompt_text).strip()
    return value


def print_result_block(result: EnrollmentResult) -> None:
    print(f"Image: {Path(result.image_path).name}")
    print(f"Face detected: {'YES' if result.face_detected else 'NO'}")
    print(f"Embedding generated: {'YES' if result.embedding_generated else 'NO'}")
    print(f"Angle: {result.angle}")
    print(f"Status: {result.status}")
    if result.reason:
        print(f"Reason: {result.reason}")
    print("-" * 40)


def main() -> int:
    configure_logging()
    args = parse_args()

    person_code = prompt_if_missing(args.person_code, "Person code: ")
    name = prompt_if_missing(args.name, "Person name: ")
    images_dir = Path(args.images_dir) if args.images_dir else (config.FACES_DIR / person_code)

    print(f"\nEnrolling '{name}' ({person_code}) from: {images_dir}\n")

    try:
        person, results = enroll_person(person_code=person_code, name=name, images_dir=images_dir)
    except FileNotFoundError as exc:
        logger.error("%s", exc)
        print(f"ERROR: {exc}")
        print(
            f"Hint: create the directory and place enrollment images there, e.g.\n"
            f"  {images_dir}/front.jpg\n"
            f"  {images_dir}/left_45.jpg\n"
            f"  ..."
        )
        return 1
    except ModelInitializationError as exc:
        logger.error("%s", exc)
        print(f"ERROR: Failed to initialize the face recognition model.\n{exc}")
        print("See README.md 'Troubleshooting' section.")
        return 1

    success_count = sum(1 for r in results if r.status == "SUCCESS")
    for result in results:
        print_result_block(result)

    print(
        f"\nDone. {success_count}/{len(results)} image(s) enrolled successfully for "
        f"{person.name} ({person.person_code})."
    )
    if success_count == 0:
        print("WARNING: No images were successfully enrolled for this person.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
