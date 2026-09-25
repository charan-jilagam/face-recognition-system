"""Pydantic schemas for API responses (and the few non-file request bodies)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    person_count: int
    embedding_count: int


class PersonResponse(BaseModel):
    id: int
    person_code: str
    name: str
    created_at: str
    embedding_count: int


class EmbeddingResponse(BaseModel):
    id: int
    angle: str
    image_path: str
    created_at: str


class EnrollmentImageResult(BaseModel):
    image_name: str
    angle: str
    face_detected: bool
    embedding_generated: bool
    status: str = Field(description="SUCCESS | REJECTED | ERROR")
    reason: str | None = None


class EnrollResponse(BaseModel):
    person: PersonResponse
    results: list[EnrollmentImageResult]
    success_count: int


class DetectedFaceResponse(BaseModel):
    bbox: list[int] = Field(description="[x1, y1, x2, y2] in the submitted image's pixel coordinates")
    det_score: float
    label: str = Field(description="Person name in UPPERCASE, or UNKNOWN")
    similarity: float
    is_known: bool
    person_id: int | None = None
    person_code: str | None = None
    best_matched_angle: str | None = None


class RecognizeResponse(BaseModel):
    faces: list[DetectedFaceResponse]
    gallery_empty: bool


class MessageResponse(BaseModel):
    message: str
