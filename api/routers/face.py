"""Face enrollment, status, deletion and live camera guidance."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from sqlalchemy.orm import Session

from api.security import client_ip, current_user, get_db, get_faces, require_admin
from app.college import settings
from app.college.core import AppError
from app.college.face import FaceService, decode_image
from app.college.models import ADMIN, User
from app.college.people import get_member, serialize_users

router = APIRouter(prefix="/api/face", tags=["face"])


def read_image(upload: UploadFile) -> bytes:
    """Size-checked read. Handlers are plain ``def`` so inference never blocks the event loop."""
    data = upload.file.read(settings.MAX_UPLOAD_BYTES + 1)
    if len(data) > settings.MAX_UPLOAD_BYTES:
        raise AppError(413, "FILE_TOO_LARGE", "Image is too large.")
    if not data:
        raise AppError(422, "INVALID_IMAGE", "The image is empty.")
    return data


@router.post("/precheck")
def precheck(request: Request, file: UploadFile = File(...), user: User = Depends(current_user),
             faces: FaceService = Depends(get_faces)) -> dict:
    """Guidance for the camera overlay; identifies nobody and stores nothing."""
    request.app.state.limiter.check(f"precheck:{user.id}", 120)
    return faces.precheck(decode_image(read_image(file)))


@router.post("/enroll/{user_id}")
def enroll(user_id: int, request: Request, files: list[UploadFile] = File(...),
                 consent: bool = Form(False), replace: bool = Form(False),
                 actor: User = Depends(require_admin), db: Session = Depends(get_db),
                 faces: FaceService = Depends(get_faces)) -> dict:
    """Name each file after its pose (front.jpg, left_30.jpg, ...)."""
    if not consent:
        raise AppError(422, "CONSENT_REQUIRED", "Record the person's consent before enrolling their face.")
    user = get_member(db, user_id)
    if user.role == ADMIN:
        raise AppError(422, "NOT_A_MEMBER", "Administrators do not mark attendance.")
    shots = [(Path(f.filename or "").stem.lower(), read_image(f)) for f in files[:9]]
    return faces.enroll(db, actor, user, shots, replace, ip=client_ip(request))


@router.get("/status/{user_id}")
def status(user_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    if user.role != ADMIN and user.id != user_id:
        raise AppError(403, "FORBIDDEN", "You do not have access to this resource.")
    item = serialize_users(db, [get_member(db, user_id)])[0]
    return {k: item[k] for k in ("face_enrolled", "face_images", "consent_at")}


@router.delete("/{user_id}")
def remove(user_id: int, user: User = Depends(current_user), db: Session = Depends(get_db),
           faces: FaceService = Depends(get_faces)) -> dict:
    """Admins may delete anyone's face data; members may withdraw their own consent."""
    if user.role != ADMIN and user.id != user_id:
        raise AppError(403, "FORBIDDEN", "You do not have access to this resource.")
    reason = "deleted by administrator" if user.role == ADMIN else "consent withdrawn by subject"
    return {"deleted": faces.delete(db, user, get_member(db, user_id), reason=reason)}
