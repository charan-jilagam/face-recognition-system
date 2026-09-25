"""Recognize faces in a single uploaded image."""

from __future__ import annotations

import logging

import cv2
import numpy as np
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status

from api.deps import AppState, get_state, verify_api_key
from api.schemas import DetectedFaceResponse, RecognizeResponse
from app import config
from app.face.recognition import EmptyGalleryError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["recognize"], dependencies=[Depends(verify_api_key)])


@router.post("/recognize", response_model=RecognizeResponse)
async def recognize(
    file: UploadFile = File(..., description="Image to run face recognition on"),
    threshold: float = Query(config.RECOGNITION_THRESHOLD, ge=0.0, le=1.0),
    state: AppState = Depends(get_state),
) -> RecognizeResponse:
    contents = await file.read()
    array = np.frombuffer(contents, dtype=np.uint8)
    image = cv2.imdecode(array, cv2.IMREAD_COLOR)
    if image is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Could not decode the uploaded file as an image.")

    try:
        outcomes = state.engine.recognize_frame(image, threshold=threshold)
    except EmptyGalleryError:
        outcomes = []

    faces = [
        DetectedFaceResponse(
            bbox=list(outcome.detected_face.bbox_xyxy),
            det_score=outcome.detected_face.det_score,
            label=outcome.match.display_label,
            similarity=outcome.match.similarity,
            is_known=outcome.match.is_known,
            person_id=outcome.match.person.id if outcome.match.person else None,
            person_code=outcome.match.person.person_code if outcome.match.person else None,
            best_matched_angle=outcome.match.best_angle,
        )
        for outcome in outcomes
    ]

    return RecognizeResponse(faces=faces, gallery_empty=state.engine.is_gallery_empty())
