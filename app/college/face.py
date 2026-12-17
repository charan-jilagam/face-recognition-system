"""Enrollment, deletion and verification, delegating to the existing engine."""

from __future__ import annotations

import threading
from datetime import timedelta
from typing import Any, Optional

import cv2
import numpy as np
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app import config
from app.college.core import AppError, audit, now_local
from app.college.models import FaceEmbedding, User
from app.face.detector import FaceDetector, ModelInitializationError
from app.face.embedder import FaceEmbedder
from app.face.enrollment import analyze_face_image
from app.face.recognition import EmptyGalleryError, RecognitionEngine
from app.utils.image_utils import check_face_quality
from app.utils.similarity import cosine_similarity, deserialize_embedding, serialize_embedding

MIN_ENROLL_IMAGES = 3
MAX_ENROLL_IMAGES = 8
# Shots of one enrollment session must look like the same person.
SAME_SESSION_MIN_SIMILARITY = 0.30
MAX_DIMENSION = 1600
NOT_RETAINED = "not-retained"  # face_embeddings.image_path is NOT NULL


def decode_image(data: bytes) -> np.ndarray:
    """Validate type and size by content, then bound the pixel dimensions."""
    if not (data.startswith(b"\xff\xd8\xff") or data.startswith(b"\x89PNG\r\n\x1a\n") or data[8:12] == b"WEBP"):
        raise AppError(415, "UNSUPPORTED_IMAGE", "Upload a JPEG, PNG or WebP image.")
    image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise AppError(400, "INVALID_IMAGE", "The image could not be read.")
    scale = MAX_DIMENSION / max(image.shape[:2])
    if scale < 1:
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    return image


def estimate_pose(landmarks: np.ndarray) -> str:
    """Coarse head yaw from the 5 SCRFD landmarks, in the unmirrored camera frame."""
    left_eye, right_eye, nose = landmarks[0], landmarks[1], landmarks[2]
    eye_distance = float(np.linalg.norm(right_eye - left_eye)) or 1.0
    offset = float(nose[0] - (left_eye[0] + right_eye[0]) / 2) / eye_distance
    if offset > 0.22:
        return "left"  # the subject's own left
    if offset < -0.22:
        return "right"
    return "front" if abs(offset) < 0.16 else "slight"


class FaceService:
    def __init__(self, detector: FaceDetector, embedder: FaceEmbedder, engine: RecognitionEngine) -> None:
        self.detector, self.embedder, self.engine = detector, embedder, engine
        self._enroll_lock = threading.Lock()
        self._gallery_version: Optional[tuple] = None

    def sync_gallery(self, db: Session, force: bool = False) -> None:
        """Reload the engine's gallery when the table changed (CLI, other workers)."""
        version = tuple(db.execute(select(func.count(), func.max(FaceEmbedding.id))).one())
        if force or version != self._gallery_version:
            self.engine.refresh_gallery()
            self._gallery_version = version

    def precheck(self, image: np.ndarray) -> dict[str, Any]:
        """Live camera guidance only. Its result is never trusted for attendance."""
        try:
            faces = self.detector.detect(image)
        except ModelInitializationError as exc:
            raise AppError(503, "MODEL_UNAVAILABLE", "Face models are not installed on the server.") from exc
        if len(faces) != 1:
            hint = "No face detected" if not faces else "Only one person in the frame, please"
            return {"faces": len(faces), "ready": False, "pose": None, "hint": hint}
        face = faces[0]
        height, width = image.shape[:2]
        x1, y1, x2, y2 = face.bbox_xyxy
        ratio = (x2 - x1) / width
        off_x, off_y = abs((x1 + x2) / 2 / width - 0.5), abs((y1 + y2) / 2 / height - 0.5)
        hint = None
        if x2 - x1 < config.MIN_FACE_SIZE_PX or ratio < 0.18:
            hint = "Move a little closer"
        elif ratio > 0.75:
            hint = "Move a little further back"
        elif off_x > 0.2 or off_y > 0.22:
            hint = "Centre your face"
        else:
            quality = check_face_quality(image, face.bbox_xyxy, face.det_score)
            if not quality.passed:
                text = " ".join(quality.reasons)
                hint = "Find better lighting" if ("dark" in text or "bright" in text) else "Hold still"
        return {"faces": 1, "ready": hint is None, "pose": estimate_pose(face.landmarks), "hint": hint}

    def enroll(
        self, db: Session, actor: User, user: User, shots: list[tuple[str, bytes]], replace: bool, ip: str = ""
    ) -> dict[str, Any]:
        """Replace or create a user's templates atomically. Images are not stored."""
        if not user.is_active:
            raise AppError(422, "ACCOUNT_INACTIVE", "Activate the account before enrolling.")
        if not MIN_ENROLL_IMAGES <= len(shots) <= MAX_ENROLL_IMAGES:
            raise AppError(422, "IMAGE_COUNT", f"Provide {MIN_ENROLL_IMAGES} to {MAX_ENROLL_IMAGES} face images.")

        with self._enroll_lock:  # duplicate check and insert must not interleave
            existing = db.scalar(select(func.count()).where(FaceEmbedding.person_id == user.person_id))
            if existing and not replace:
                raise AppError(409, "ALREADY_ENROLLED", "Face already enrolled. Choose re-enroll to replace it.")

            results, accepted = [], []
            for angle, data in shots:
                angle = angle if angle in config.KNOWN_ANGLE_LABELS else config.DEFAULT_ANGLE_LABEL
                analysis = analyze_face_image(self.detector, self.embedder, decode_image(data))
                if analysis.status == "ERROR":
                    raise AppError(503, "MODEL_UNAVAILABLE", "The face engine could not process images.")
                results.append({"angle": angle, "status": analysis.status, "reason": analysis.reason})
                if analysis.embedding is not None:
                    accepted.append((angle, analysis.embedding, len(results) - 1))

            if accepted:
                anchor = next((e for a, e, _ in accepted if a == "front"), accepted[0][1])
                for angle, embedding, index in list(accepted):
                    if cosine_similarity(anchor, embedding) < SAME_SESSION_MIN_SIMILARITY:
                        results[index] = {"angle": angle, "status": "REJECTED",
                                          "reason": "Does not match the other images."}
                        accepted = [a for a in accepted if a[2] != index]

            angles = {a for a, _, _ in accepted}
            if len(accepted) < MIN_ENROLL_IMAGES or "front" not in angles or len(angles) < 2:
                raise AppError(422, "ENROLLMENT_FAILED",
                               "Need at least 3 good images including a front view and a turned view.",
                               {"results": results})

            self._reject_duplicate_identity(db, user, [e for _, e, _ in accepted])
            stamp = now_local().astimezone().isoformat()
            db.execute(delete(FaceEmbedding).where(FaceEmbedding.person_id == user.person_id))
            db.add_all(
                FaceEmbedding(person_id=user.person_id, angle=angle, embedding=serialize_embedding(embedding),
                              image_path=NOT_RETAINED, created_at=stamp)
                for angle, embedding, _ in accepted
            )
            user.consent_at, user.consent_recorded_by = now_local(), actor.id
            audit(db, actor, "face.reenroll" if existing else "face.enroll", "user", user.id,
                  new={"images": len(accepted), "consent": True}, ip=ip)
            db.commit()
            self.sync_gallery(db, force=True)
        return {"enrolled": len(accepted), "results": results}

    def _reject_duplicate_identity(self, db: Session, user: User, embeddings: list[np.ndarray]) -> None:
        others = db.execute(
            select(FaceEmbedding.embedding).where(FaceEmbedding.person_id != user.person_id)
        ).scalars()
        threshold = config.RECOGNITION_THRESHOLD
        for blob in others:
            stored = deserialize_embedding(blob)
            if any(cosine_similarity(stored, e) >= threshold for e in embeddings):
                raise AppError(409, "DUPLICATE_FACE", "This face is already enrolled under a different ID.")

    def delete(self, db: Session, actor: Optional[User], user: User, reason: str = "") -> int:
        """Erase a user's templates, including any images saved by older flows."""
        rows = db.scalars(select(FaceEmbedding).where(FaceEmbedding.person_id == user.person_id)).all()
        faces_root = config.FACES_DIR.resolve()
        for row in rows:
            if row.image_path != NOT_RETAINED:
                path = config.PROJECT_ROOT.joinpath(row.image_path).resolve()
                if faces_root in path.parents:
                    path.unlink(missing_ok=True)
            db.delete(row)
        user.consent_at = user.consent_recorded_by = None
        if rows:
            audit(db, actor, "face.delete", "user", user.id, old={"images": len(rows)}, reason=reason)
        db.commit()
        self.sync_gallery(db, force=True)
        return len(rows)

    def purge_expired(self, db: Session, retention_days: int) -> int:
        """Retention rule: erase templates of accounts deactivated long enough ago."""
        cutoff = now_local() - timedelta(days=retention_days)
        users = db.scalars(select(User).where(User.is_active.is_(False), User.deactivated_at <= cutoff)).all()
        return sum(1 for u in users if self.delete(db, None, u, reason="retention period elapsed"))

    def verify(self, db: Session, user: User, image: np.ndarray, threshold: float) -> tuple[float, str, str]:
        """Check that the single face in ``image`` is ``user``.

        Returns:
            (similarity, code, message); code is "OK" on success.
        """
        try:
            self.sync_gallery(db)
            faces = self.detector.detect(image)
            if not faces:
                return 0.0, "FACE_NOT_DETECTED", "No face detected. Look straight at the camera."
            if len(faces) > 1:
                return 0.0, "MULTIPLE_FACES", "More than one face is in the frame."
            embedding = self.embedder.embed(image, faces[0].landmarks)
        except ModelInitializationError as exc:
            raise AppError(503, "MODEL_UNAVAILABLE", "Face models are not installed on the server.") from exc
        except ValueError:
            return 0.0, "FACE_NOT_RECOGNIZED", "The face could not be processed. Try again."
        try:
            match = self.engine.match_embedding(embedding, threshold=threshold)
        except EmptyGalleryError:
            return 0.0, "FACE_NOT_ENROLLED", "Your face is not enrolled yet. Contact the administrator."
        if match.is_known and match.person and match.person.id == user.person_id:
            return match.similarity, "OK", "Face verified."

        own = db.execute(select(FaceEmbedding.embedding).where(FaceEmbedding.person_id == user.person_id)).scalars()
        best = max((cosine_similarity(embedding, deserialize_embedding(b)) for b in own), default=None)
        if best is None:
            return 0.0, "FACE_NOT_ENROLLED", "Your face is not enrolled yet. Contact the administrator."
        if best >= threshold * 0.6 and not match.is_known:
            return best, "LOW_SIMILARITY", "Face similarity is below the threshold. Improve lighting and retry."
        return best, "FACE_NOT_RECOGNIZED", "This face does not match your enrolled profile."
