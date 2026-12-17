"""Enroll, list, and delete people and their embeddings.

Enrollment mirrors the CLI/Streamlit flow exactly: uploaded files are saved
under data/faces/<person_code>/, then run through the same
enroll_single_image() pipeline (detect -> quality check -> align+embed ->
store). The angle for each image is taken from its filename (e.g.
"front.jpg", "left_45.jpg") via the same convention the CLI uses -- name
the file you upload accordingly, or it's tagged "unspecified".
"""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from api.deps import AppState, get_state, verify_api_key
from api.schemas import (
    EmbeddingResponse,
    EnrollmentImageResult,
    EnrollResponse,
    MessageResponse,
    PersonResponse,
)
from app import config
from app.college.people import CODE_RE
from app.database.db import DatabaseError
from app.database.models import (
    delete_embedding as db_delete_embedding,
    delete_person as db_delete_person,
    get_embeddings_for_person,
    get_or_create_person,
    list_persons,
)
from app.face.enrollment import enroll_single_image
from app.utils.image_utils import angle_label_from_filename

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["persons"], dependencies=[Depends(verify_api_key)])

_SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


@router.get("/persons", response_model=list[PersonResponse])
def list_all_persons(state: AppState = Depends(get_state)) -> list[PersonResponse]:
    persons = list_persons(state.engine.db_path)
    return [
        PersonResponse(
            id=p.id,
            person_code=p.person_code,
            name=p.name,
            created_at=p.created_at,
            embedding_count=len(get_embeddings_for_person(p.id, state.engine.db_path)),
        )
        for p in persons
    ]


@router.get("/persons/{person_id}/embeddings", response_model=list[EmbeddingResponse])
def list_person_embeddings(person_id: int, state: AppState = Depends(get_state)) -> list[EmbeddingResponse]:
    records = get_embeddings_for_person(person_id, state.engine.db_path)
    return [
        EmbeddingResponse(id=r.id, angle=r.angle, image_path=r.image_path, created_at=r.created_at)
        for r in records
    ]


@router.post("/persons", response_model=EnrollResponse)
async def enroll_person(
    person_code: str = Form(..., description="Unique person code, e.g. EMP001"),
    name: str = Form(..., description="Person's full name"),
    files: list[UploadFile] = File(..., description="Face image(s), named e.g. front.jpg, left_45.jpg"),
    state: AppState = Depends(get_state),
) -> EnrollResponse:
    """Enroll a person from one or more face images.

    Name each uploaded file after its pose (front.jpg, left_45.jpg, ...) so
    the angle is captured automatically -- same convention as the CLI.
    """
    if not files:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "At least one image file is required.")

    if not CODE_RE.match(person_code):  # it becomes a directory name below
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "person_code may use letters, digits, '-' and '_' only.")

    person = get_or_create_person(person_code=person_code, name=name, db_path=state.engine.db_path)
    person_dir = config.FACES_DIR / person_code
    person_dir.mkdir(parents=True, exist_ok=True)

    results: list[EnrollmentImageResult] = []
    for i, upload in enumerate(files):
        original_name = upload.filename or f"image_{i}.jpg"
        if Path(original_name).suffix.lower() not in _SUPPORTED_EXTENSIONS:
            original_name = f"{original_name}.jpg"
        angle = angle_label_from_filename(original_name)  # derive BEFORE the index prefix below

        dest_path = person_dir / f"{i:02d}_{original_name}"
        contents = await upload.read()
        dest_path.write_bytes(contents)

        result = enroll_single_image(
            state.detector, state.embedder, person.id, dest_path, angle=angle, db_path=state.engine.db_path
        )
        results.append(
            EnrollmentImageResult(
                image_name=original_name,
                angle=result.angle,
                face_detected=result.face_detected,
                embedding_generated=result.embedding_generated,
                status=result.status,
                reason=result.reason,
            )
        )

    success_count = sum(1 for r in results if r.status == "SUCCESS")
    if success_count > 0:
        state.engine.refresh_gallery()

    return EnrollResponse(
        person=PersonResponse(
            id=person.id,
            person_code=person.person_code,
            name=person.name,
            created_at=person.created_at,
            embedding_count=len(get_embeddings_for_person(person.id, state.engine.db_path)),
        ),
        results=results,
        success_count=success_count,
    )


@router.delete("/persons/{person_id}", response_model=MessageResponse)
def delete_person(person_id: int, state: AppState = Depends(get_state)) -> MessageResponse:
    try:
        deleted = db_delete_person(person_id, state.engine.db_path)
    except DatabaseError:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This person has an attendance account. Deactivate it or delete only the face data.",
        ) from None
    if not deleted:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"No person with id {person_id}.")
    state.engine.refresh_gallery()
    return MessageResponse(message=f"Deleted person {person_id}.")


@router.delete("/embeddings/{embedding_id}", response_model=MessageResponse)
def delete_embedding(embedding_id: int, state: AppState = Depends(get_state)) -> MessageResponse:
    deleted = db_delete_embedding(embedding_id, state.engine.db_path)
    if not deleted:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"No embedding with id {embedding_id}.")
    state.engine.refresh_gallery()
    return MessageResponse(message=f"Deleted embedding {embedding_id}.")
