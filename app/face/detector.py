"""SCRFD face detection, run directly through ONNX Runtime.

This reimplements the SCRFD post-processing (anchor generation, distance
decoding, NMS) that the model's own architecture requires -- previously
handled internally by the `insightface` package, which we no longer depend
on. The math here (anchor center formula, distance->bbox / distance->kps
decoding) is fixed by how det_10g.onnx was trained and exported; it is not
a stylistic choice, it's what the output tensors mean.

Expects a 9-output SCRFD model exported with keypoints (score/bbox/kps for
each of 3 feature-pyramid strides), which is what det_10g.onnx (part of the
official "buffalo_l" pack) provides. See app/config.py for the exact model
path and README.md for how to obtain the file.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import cv2
import numpy as np

from app import config
from app.face.onnx_backend import ModelInitializationError, load_onnx_session

logger = logging.getLogger(__name__)

# Re-exported so callers (enrollment.py, recognition.py, scripts) can catch
# this without importing app.face.onnx_backend directly.
__all__ = ["DetectedFace", "FaceDetector", "ModelInitializationError"]


@dataclass(frozen=True)
class DetectedFace:
    """A single detected face: location + confidence + alignment landmarks.

    Embeddings are NOT produced here -- unlike the old insightface-backed
    detector, SCRFD and ArcFace are now two independent ONNX models, so
    embedding happens separately in app/face/embedder.py using these
    landmarks to align the face first.
    """

    bbox_xyxy: tuple[int, int, int, int]
    det_score: float
    landmarks: np.ndarray  # 5-point keypoints, shape (5, 2), in ORIGINAL image coordinates


def _distance_to_bbox(points: np.ndarray, distance: np.ndarray) -> np.ndarray:
    """Decode SCRFD's (left, top, right, bottom) distance predictions to boxes."""
    x1 = points[:, 0] - distance[:, 0]
    y1 = points[:, 1] - distance[:, 1]
    x2 = points[:, 0] + distance[:, 2]
    y2 = points[:, 1] + distance[:, 3]
    return np.stack([x1, y1, x2, y2], axis=-1)


def _distance_to_kps(points: np.ndarray, distance: np.ndarray) -> np.ndarray:
    """Decode SCRFD's per-keypoint (dx, dy) distance predictions to points."""
    preds = []
    for i in range(0, distance.shape[1], 2):
        px = points[:, i % 2] + distance[:, i]
        py = points[:, i % 2 + 1] + distance[:, i + 1]
        preds.append(px)
        preds.append(py)
    return np.stack(preds, axis=-1)


def _nms(boxes: np.ndarray, scores: np.ndarray, iou_threshold: float) -> list[int]:
    """Standard greedy non-maximum suppression. Returns kept indices."""
    x1, y1, x2, y2 = boxes[:, 0], boxes[:, 1], boxes[:, 2], boxes[:, 3]
    areas = (x2 - x1 + 1) * (y2 - y1 + 1)
    order = scores.argsort()[::-1]

    keep: list[int] = []
    while order.size > 0:
        i = order[0]
        keep.append(int(i))
        xx1 = np.maximum(x1[i], x1[order[1:]])
        yy1 = np.maximum(y1[i], y1[order[1:]])
        xx2 = np.minimum(x2[i], x2[order[1:]])
        yy2 = np.minimum(y2[i], y2[order[1:]])
        w = np.maximum(0.0, xx2 - xx1 + 1)
        h = np.maximum(0.0, yy2 - yy1 + 1)
        inter = w * h
        iou = inter / (areas[i] + areas[order[1:]] - inter)
        remaining = np.where(iou <= iou_threshold)[0]
        order = order[remaining + 1]
    return keep


class FaceDetector:
    """SCRFD face detector backed directly by an ONNX Runtime session."""

    def __init__(
        self,
        model_path=config.DETECTION_MODEL_PATH,
        input_size: tuple[int, int] = config.DETECTOR_INPUT_SIZE,
        det_thresh: float = config.DETECTION_CONFIDENCE_THRESHOLD,
        nms_thresh: float = config.DETECTION_NMS_THRESHOLD,
        providers: list[str] | None = None,
    ) -> None:
        self._model_path = model_path
        self._input_size = input_size  # (width, height)
        self._det_thresh = det_thresh
        self._nms_thresh = nms_thresh
        self._providers = providers or config.ONNX_PROVIDERS
        self._session = None
        self._input_name: str | None = None
        self._output_names: list[str] | None = None
        self._center_cache: dict[tuple[int, int, int], np.ndarray] = {}

    def _ensure_loaded(self) -> None:
        if self._session is not None:
            return
        self._session = load_onnx_session(self._model_path, self._providers, "SCRFD detector")
        self._input_name = self._session.get_inputs()[0].name
        self._output_names = [o.name for o in self._session.get_outputs()]
        if len(self._output_names) != 9:
            raise ModelInitializationError(
                f"Expected a 9-output SCRFD model (scores+bboxes+kps for 3 strides), "
                f"but {self._model_path} has {len(self._output_names)} outputs. "
                "Make sure det_10g.onnx from the buffalo_l pack was used, not a "
                "different SCRFD variant."
            )

    def _preprocess(self, image_bgr: np.ndarray) -> tuple[np.ndarray, float]:
        """Letterbox-resize to the model's input size and normalize.

        Returns:
            (nchw_blob, det_scale) where det_scale maps model-space
            coordinates back to the original image via division.
        """
        input_w, input_h = self._input_size
        img_h, img_w = image_bgr.shape[:2]

        im_ratio = img_h / img_w
        model_ratio = input_h / input_w
        if im_ratio > model_ratio:
            new_h = input_h
            new_w = int(round(new_h / im_ratio))
        else:
            new_w = input_w
            new_h = int(round(new_w * im_ratio))
        det_scale = new_h / img_h

        resized = cv2.resize(image_bgr, (new_w, new_h))
        canvas = np.zeros((input_h, input_w, 3), dtype=np.uint8)
        canvas[:new_h, :new_w, :] = resized

        blob = cv2.dnn.blobFromImage(
            canvas,
            1.0 / config.SCRFD_INPUT_STD,
            (input_w, input_h),
            (config.SCRFD_INPUT_MEAN, config.SCRFD_INPUT_MEAN, config.SCRFD_INPUT_MEAN),
            swapRB=True,  # BGR (OpenCV) -> RGB (model expects RGB)
        )
        return blob, det_scale

    def _anchor_centers(self, height: int, width: int, stride: int) -> np.ndarray:
        key = (height, width, stride)
        cached = self._center_cache.get(key)
        if cached is not None:
            return cached

        centers = np.stack(np.mgrid[:height, :width][::-1], axis=-1).astype(np.float32)
        centers = (centers * stride).reshape((-1, 2))
        if config.SCRFD_NUM_ANCHORS > 1:
            centers = np.stack([centers] * config.SCRFD_NUM_ANCHORS, axis=1).reshape((-1, 2))

        if len(self._center_cache) < 100:
            self._center_cache[key] = centers
        return centers

    def detect(self, image_bgr: np.ndarray) -> list[DetectedFace]:
        """Detect all faces in a BGR image.

        Raises:
            ModelInitializationError: If the model failed to load.
        """
        self._ensure_loaded()
        assert self._session is not None and self._input_name is not None and self._output_names is not None

        blob, det_scale = self._preprocess(image_bgr)
        outputs = self._session.run(self._output_names, {self._input_name: blob})

        input_h, input_w = blob.shape[2], blob.shape[3]
        fmc = len(config.SCRFD_FEATURE_STRIDES)  # feature map count == number of strides

        all_scores = []
        all_bboxes = []
        all_kps = []

        for idx, stride in enumerate(config.SCRFD_FEATURE_STRIDES):
            scores = outputs[idx].reshape(-1)
            bbox_preds = outputs[idx + fmc].reshape(-1, 4) * stride
            kps_preds = outputs[idx + fmc * 2].reshape(-1, 10) * stride

            height, width = input_h // stride, input_w // stride
            centers = self._anchor_centers(height, width, stride)

            keep = np.where(scores >= self._det_thresh)[0]
            if keep.size == 0:
                continue

            all_scores.append(scores[keep])
            all_bboxes.append(_distance_to_bbox(centers[keep], bbox_preds[keep]))
            all_kps.append(_distance_to_kps(centers[keep], kps_preds[keep]))

        if not all_scores:
            return []

        scores = np.concatenate(all_scores)
        bboxes = np.concatenate(all_bboxes)
        kps = np.concatenate(all_kps).reshape(-1, 5, 2)

        keep_idx = _nms(bboxes, scores, self._nms_thresh)

        results: list[DetectedFace] = []
        for i in keep_idx:
            box = bboxes[i] / det_scale
            pts = kps[i] / det_scale
            x1, y1, x2, y2 = box.astype(int).tolist()
            results.append(
                DetectedFace(
                    bbox_xyxy=(x1, y1, x2, y2),
                    det_score=float(scores[i]),
                    landmarks=pts.astype(np.float32),
                )
            )
        return results
