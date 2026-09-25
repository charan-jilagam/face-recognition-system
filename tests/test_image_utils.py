"""Tests for app.utils.image_utils quality checks."""

from __future__ import annotations

import numpy as np
import pytest

from app import config
from app.utils.image_utils import (
    ImageLoadError,
    angle_label_from_filename,
    check_face_quality,
    compute_blur_variance,
    compute_mean_brightness,
    load_image,
)


def test_load_image_missing_file_raises(tmp_path):
    with pytest.raises(ImageLoadError):
        load_image(tmp_path / "does_not_exist.jpg")


def test_load_image_corrupt_file_raises(tmp_path):
    bad_file = tmp_path / "not_an_image.jpg"
    bad_file.write_bytes(b"this is not a real image")
    with pytest.raises(ImageLoadError):
        load_image(bad_file)


def test_angle_label_from_filename_known_angle():
    assert angle_label_from_filename("left_45.jpg") == "left_45"
    assert angle_label_from_filename("FRONT.PNG") == "front"


def test_angle_label_from_filename_unknown_falls_back():
    assert angle_label_from_filename("random_photo.jpg") == config.DEFAULT_ANGLE_LABEL


def test_check_face_quality_rejects_tiny_face():
    frame = np.full((200, 200, 3), 128, dtype=np.uint8)
    result = check_face_quality(frame, (10, 10, 20, 20), detection_score=0.95)
    assert result.passed is False
    assert any("too small" in r for r in result.reasons)


def test_check_face_quality_rejects_low_confidence():
    frame = np.full((300, 300, 3), 128, dtype=np.uint8)
    result = check_face_quality(frame, (10, 10, 200, 200), detection_score=0.1)
    assert result.passed is False
    assert any("confidence" in r for r in result.reasons)


def test_check_face_quality_rejects_dark_image():
    frame = np.full((300, 300, 3), 5, dtype=np.uint8)
    result = check_face_quality(frame, (10, 10, 200, 200), detection_score=0.95)
    assert result.passed is False
    assert any("too dark" in r for r in result.reasons)


def test_check_face_quality_rejects_bright_image():
    frame = np.full((300, 300, 3), 250, dtype=np.uint8)
    result = check_face_quality(frame, (10, 10, 200, 200), detection_score=0.95)
    assert result.passed is False
    assert any("too bright" in r for r in result.reasons)


def test_check_face_quality_passes_well_formed_face():
    rng = np.random.default_rng(0)
    # High-variance random noise avoids the blur check (blur relies on
    # variance of the Laplacian, which needs local contrast).
    frame = rng.integers(0, 255, size=(300, 300, 3), dtype=np.uint8)
    result = check_face_quality(frame, (10, 10, 210, 210), detection_score=0.95)
    assert result.passed is True
    assert result.reasons == []


def test_compute_blur_variance_flat_image_is_zero():
    flat = np.full((100, 100), 128, dtype=np.uint8)
    assert compute_blur_variance(flat) == pytest.approx(0.0, abs=1e-6)


def test_compute_mean_brightness():
    image = np.full((10, 10), 100, dtype=np.uint8)
    assert compute_mean_brightness(image) == pytest.approx(100.0)
