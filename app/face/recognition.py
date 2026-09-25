"""Recognition pipeline: face -> embedding -> similarity search -> identity.

Two aggregation strategies for people with multiple enrollment embeddings
(see app/config.py AGGREGATION_METHOD):

  "max"     (default) - compare the probe embedding against every stored
            embedding for every person and take, per person, the maximum
            similarity. This is robust to pose variation because it lets
            e.g. a "left_45" probe match best against a "left_45" enrollment
            image rather than being diluted by averaging with a very
            different front-facing embedding.

  "average" - collapse each person's embeddings into a single re-normalized
            mean template first, then compare the probe once per person.
            Cheaper at query time (O(#people) instead of O(#embeddings)) and
            can be more stable with many enrollment images, but can blur
            together very different poses. Provided as an alternative; see
            `match_average`.

Either way, identity is decided ONLY by embedding similarity -- angle labels
are metadata and are never used as a classification signal.
"""

from __future__ import annotations

import logging
import threading
from collections import defaultdict
from dataclasses import dataclass
from typing import Optional

import numpy as np

from app import config
from app.database.models import FaceEmbeddingRecord, Person, get_all_embeddings, list_persons
from app.face.detector import DetectedFace, FaceDetector
from app.face.embedder import FaceEmbedder, InvalidEmbeddingError
from app.utils.similarity import average_embeddings, cosine_similarity

logger = logging.getLogger(__name__)

UNKNOWN_LABEL = "UNKNOWN"


@dataclass(frozen=True)
class MatchResult:
    """Result of matching a single probe embedding against the gallery."""

    person: Optional[Person]  # None when below threshold (UNKNOWN)
    similarity: float
    best_angle: Optional[str]  # which enrolled angle produced the best score ("max" mode only)
    is_known: bool

    @property
    def display_label(self) -> str:
        return self.person.name.upper() if self.is_known and self.person else UNKNOWN_LABEL


@dataclass(frozen=True)
class FaceRecognitionOutcome:
    """A detected face plus its match result, ready for drawing/reporting."""

    detected_face: DetectedFace
    match: MatchResult


class EmptyGalleryError(RuntimeError):
    """Raised when recognition is attempted but no one is enrolled yet."""


class RecognitionEngine:
    """Loads the enrolled gallery once and matches probe faces against it.

    Call `refresh_gallery()` if new people are enrolled while this engine
    instance is alive (e.g. long-running webcam session, or a web/mobile API
    server handling many requests).

    Thread-safety: a single RecognitionEngine instance may be shared across
    concurrent requests (as the FastAPI backend under api/ does). An
    internal lock protects `refresh_gallery()` and the gallery snapshot read
    at the start of `match_embedding()`, so a request never sees a
    partially-updated gallery (e.g. new persons but stale embeddings) while
    another request concurrently enrolls someone. ONNX Runtime sessions
    (FaceDetector/FaceEmbedder) are separately thread-safe for concurrent
    inference calls, so detection/embedding itself needs no locking here.
    """

    def __init__(
        self,
        detector: FaceDetector,
        embedder: FaceEmbedder,
        threshold: float = config.RECOGNITION_THRESHOLD,
        aggregation: str = config.AGGREGATION_METHOD,
        db_path: Optional[str] = None,
    ) -> None:
        self.detector = detector
        self.embedder = embedder
        self.threshold = threshold
        self.aggregation = aggregation
        self.db_path = db_path
        self._lock = threading.RLock()
        self._persons_by_id: dict[int, Person] = {}
        self._embeddings: list[FaceEmbeddingRecord] = []
        self._templates_by_person: dict[int, np.ndarray] = {}
        self.refresh_gallery()

    def refresh_gallery(self) -> None:
        """(Re)load all persons and embeddings from the database."""
        persons = list_persons(self.db_path)
        persons_by_id = {p.id: p for p in persons}
        embeddings = get_all_embeddings(self.db_path)

        templates_by_person: dict[int, np.ndarray] = {}
        if self.aggregation == "average":
            grouped: dict[int, list[np.ndarray]] = defaultdict(list)
            for record in embeddings:
                grouped[record.person_id].append(record.embedding)
            templates_by_person = {
                person_id: average_embeddings(vectors) for person_id, vectors in grouped.items()
            }

        with self._lock:
            self._persons_by_id = persons_by_id
            self._embeddings = embeddings
            self._templates_by_person = templates_by_person

        logger.info(
            "Recognition gallery loaded: %d person(s), %d embedding(s), aggregation=%s",
            len(persons_by_id),
            len(embeddings),
            self.aggregation,
        )

    def is_gallery_empty(self) -> bool:
        with self._lock:
            return len(self._embeddings) == 0

    def match_embedding(self, probe_embedding: np.ndarray, threshold: Optional[float] = None) -> MatchResult:
        """Match one probe embedding against the loaded gallery.

        Args:
            threshold: Override `self.threshold` for this call only, without
                mutating shared state -- safe to pass a different value per
                request even when this engine is shared across concurrent
                API requests (see api/routers/recognize.py). Defaults to
                `self.threshold` when omitted.

        Raises:
            EmptyGalleryError: If no one is enrolled yet.
        """
        effective_threshold = self.threshold if threshold is None else threshold

        with self._lock:
            embeddings = self._embeddings
            persons_by_id = self._persons_by_id
            templates_by_person = self._templates_by_person

        if not embeddings:
            raise EmptyGalleryError(
                "No enrolled faces in the database. Enroll at least one person first."
            )

        if self.aggregation == "average":
            best_person_id, best_similarity = self._match_average(probe_embedding, templates_by_person)
            best_angle = None
        else:
            best_person_id, best_similarity, best_angle = self._match_max(probe_embedding, embeddings)

        is_known = best_similarity >= effective_threshold
        person = persons_by_id.get(best_person_id) if is_known else None

        return MatchResult(
            person=person,
            similarity=best_similarity,
            best_angle=best_angle,
            is_known=is_known,
        )

    def _match_max(
        self, probe_embedding: np.ndarray, embeddings: list[FaceEmbeddingRecord]
    ) -> tuple[Optional[int], float, Optional[str]]:
        """Default strategy: max similarity across ALL stored embeddings."""
        best_person_id: Optional[int] = None
        best_similarity = -1.0
        best_angle: Optional[str] = None

        for record in embeddings:
            similarity = cosine_similarity(probe_embedding, record.embedding)
            if similarity > best_similarity:
                best_similarity = similarity
                best_person_id = record.person_id
                best_angle = record.angle

        return best_person_id, best_similarity, best_angle

    def _match_average(
        self, probe_embedding: np.ndarray, templates_by_person: dict[int, np.ndarray]
    ) -> tuple[Optional[int], float]:
        """Alternative strategy: compare against each person's mean template."""
        best_person_id: Optional[int] = None
        best_similarity = -1.0

        for person_id, template in templates_by_person.items():
            similarity = cosine_similarity(probe_embedding, template)
            if similarity > best_similarity:
                best_similarity = similarity
                best_person_id = person_id

        return best_person_id, best_similarity

    def recognize_frame(
        self, frame_bgr: np.ndarray, threshold: Optional[float] = None
    ) -> list[FaceRecognitionOutcome]:
        """Detect all faces in a frame/image and match each against the gallery.

        Faces with invalid/degenerate embeddings are skipped with a warning
        rather than raising, so a single bad detection doesn't break a
        live webcam loop. `threshold` is a per-call override; see
        `match_embedding`.
        """
        detections = self.detector.detect(frame_bgr)
        outcomes: list[FaceRecognitionOutcome] = []

        for face in detections:
            try:
                embedding = self.embedder.embed(frame_bgr, face.landmarks)
            except InvalidEmbeddingError as exc:
                logger.warning("Skipping face with invalid embedding: %s", exc)
                continue

            try:
                match = self.match_embedding(embedding, threshold=threshold)
            except EmptyGalleryError:
                match = MatchResult(person=None, similarity=0.0, best_angle=None, is_known=False)

            outcomes.append(FaceRecognitionOutcome(detected_face=face, match=match))

        return outcomes
