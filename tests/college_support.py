"""Stub face models and helpers for API tests (no ONNX files needed).

A test image is noise whose top-left pixel says how many faces it "contains",
whose identity it is and which way the head is turned.
"""

from __future__ import annotations

import itertools

import cv2
import numpy as np

from app.face.detector import DetectedFace

POSES = {"front": 0.0, "left": 0.35, "right": -0.35}
_noise = itertools.count(1)


def face_png(identity: int, pose: str = "front", faces: int = 1) -> bytes:
    rng = np.random.default_rng(next(_noise))  # every capture is unique
    image = rng.integers(60, 200, size=(240, 320, 3), dtype=np.uint8)
    image[0, 0] = (faces, identity, list(POSES).index(pose))
    return cv2.imencode(".png", image)[1].tobytes()


class StubDetector:
    def __init__(self, *args, **kwargs) -> None:
        pass

    def detect(self, image):
        count, _, pose = (int(v) for v in image[0, 0])
        nose_x = 160 + 40 * list(POSES.values())[pose]
        landmarks = np.array([[140, 100], [180, 100], [nose_x, 125], [145, 150], [175, 150]], dtype=np.float32)
        return [DetectedFace((90, 50, 230, 200), 0.99, landmarks) for _ in range(count)]


class StubEmbedder:
    def __init__(self, *args, **kwargs) -> None:
        pass

    def embed(self, image, landmarks):
        identity = int(image[0, 0, 1])
        base = np.random.default_rng(1000 + identity).normal(size=512)
        noise = np.random.default_rng(int(image[10].sum())).normal(size=512) * 0.2
        vector = (base + noise).astype(np.float32)
        return vector / np.linalg.norm(vector)
