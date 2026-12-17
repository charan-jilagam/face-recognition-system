"""Students, faculty and non-teaching staff: CRUD, search, CSV import/export."""

from __future__ import annotations

import csv
import io
from typing import Optional

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile
from pydantic import ValidationError
from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session

from api.college_schemas import MemberCreate, MemberUpdate
from api.security import client_ip, get_db, require_admin
from app.college import people, settings
from app.college.core import AppError, audit, check_password_strength, temporary_password
from app.college.models import FACULTY, STAFF, STUDENT, Department, FaceEmbedding, Person, Student, User

DEFAULT_PAGE = 20


def csv_response(filename: str, header: list[str], rows: list[list]) -> Response:
    """CSV download with spreadsheet formula injection neutralised."""

    def safe(value):
        if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
            return "'" + value
        return "" if value is None else value

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(header)
    writer.writerows([[safe(v) for v in row] for row in rows])
    return Response("\ufeff" + buffer.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def paginate(db: Session, query, page: int, page_size: int):
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    items = db.scalars(query.offset((page - 1) * page_size).limit(page_size)).unique().all()
    return total, items


def _query(role: str, q: str, department_id: Optional[int], active: Optional[bool],
           face: Optional[bool], year: Optional[int], section: Optional[str]):
    profile = people.PROFILE_MODELS[role]
    query = (select(User).join(Person, User.person_id == Person.id).join(profile, profile.user_id == User.id)
             .where(User.role == role).order_by(Person.name, User.id))
    if q:
        like = f"%{q.strip()}%"
        fields = [Person.name.ilike(like), Person.person_code.ilike(like), User.email.ilike(like)]
        if role == STUDENT:
            fields.append(Student.roll_number.ilike(like))
        query = query.where(or_(*fields))
    if department_id:
        query = query.where(profile.department_id == department_id)
    if active is not None:
        query = query.where(User.is_active.is_(active))
    if face is not None:
        enrolled = exists().where(FaceEmbedding.person_id == User.person_id)
        query = query.where(enrolled if face else ~enrolled)
    if role == STUDENT and year:
        query = query.where(Student.year == year)
    if role == STUDENT and section:
        query = query.where(Student.section == section)
    return query


def build_router(prefix: str, role: str) -> APIRouter:
    router = APIRouter(prefix=f"/api/{prefix}", tags=[prefix], dependencies=[Depends(require_admin)])
    columns = ["code", "name", "email", "phone", "department_code", "joining_date"]
    columns += ["roll_number", "course", "year", "section"] if role == STUDENT else ["designation"]

    @router.get("")
    def index(q: str = "", department_id: Optional[int] = None, active: Optional[bool] = None,
              face: Optional[bool] = None, year: Optional[int] = None, section: Optional[str] = None,
              page: int = Query(1, ge=1), page_size: int = Query(DEFAULT_PAGE, ge=1, le=100),
              db: Session = Depends(get_db)) -> dict:
        total, items = paginate(db, _query(role, q, department_id, active, face, year, section), page, page_size)
        return {"items": people.serialize_users(db, items), "total": total, "page": page, "page_size": page_size}

    @router.post("", status_code=201)
    def create(body: MemberCreate, actor: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
        password = body.password or temporary_password()
        if body.password:
            check_password_strength(body.password)
        user = people.create_account(db, actor, role, body.model_dump(exclude={"password"}), password)
        db.commit()
        item = people.serialize_users(db, [user])[0]
        if not body.password:
            item["temporary_password"] = password  # shown once
        return item

    @router.get("/export")
    def export(q: str = "", department_id: Optional[int] = None, active: Optional[bool] = None,
               db: Session = Depends(get_db)) -> Response:
        users = db.scalars(_query(role, q, department_id, active, None, None, None)).unique().all()
        codes = {d.id: d.code for d in db.scalars(select(Department))}
        rows = []
        for item in people.serialize_users(db, users):
            item["department_code"] = codes.get(item.get("department_id"), "")
            rows.append([item.get(c) for c in columns] +
                        ["active" if item["is_active"] else "inactive", "yes" if item["face_enrolled"] else "no"])
        return csv_response(f"{prefix}.csv", columns + ["account_status", "face_enrolled"], rows)

    @router.get("/import-template")
    def template() -> Response:
        return csv_response(f"{prefix}-import-template.csv", columns, [])

    @router.post("/import")
    def import_csv(request: Request, file: UploadFile = File(...), actor: User = Depends(require_admin),
                         db: Session = Depends(get_db)) -> dict:
        data = file.file.read(settings.MAX_CSV_BYTES + 1)
        if len(data) > settings.MAX_CSV_BYTES:
            raise AppError(413, "FILE_TOO_LARGE", "CSV must be 1 MB or smaller.")
        try:
            reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
            rows = list(reader)
        except (UnicodeDecodeError, csv.Error):
            raise AppError(422, "INVALID_CSV", "Upload a UTF-8 CSV file.") from None
        if not rows or not {"code", "name", "email"} <= set(reader.fieldnames or []):
            raise AppError(422, "INVALID_CSV", "CSV needs a header with at least code, name and email.")
        if len(rows) > settings.MAX_CSV_ROWS:
            raise AppError(422, "TOO_MANY_ROWS", f"Import at most {settings.MAX_CSV_ROWS} rows at a time.")

        departments = {d.code.lower(): d.id for d in db.scalars(select(Department))}
        created, errors = [], []
        for line, row in enumerate(rows, start=2):
            values = {k: v.strip() for k, v in row.items() if k in columns and v and v.strip()}
            code = values.pop("department_code", "")
            try:
                if code:
                    if code.lower() not in departments:
                        raise AppError(422, "INVALID_DEPARTMENT", f"Unknown department code '{code}'.")
                    values["department_id"] = departments[code.lower()]
                body = MemberCreate(**values)
                password = temporary_password()
                people.create_account(db, actor, role, body.model_dump(exclude={"password"}), password)
                db.commit()  # each row stands alone
                created.append({"code": body.code, "name": body.name, "temporary_password": password})
            except ValidationError as exc:
                db.rollback()
                first = exc.errors()[0]
                errors.append({"line": line, "message": f"{'.'.join(map(str, first['loc']))}: {first['msg']}"})
            except AppError as exc:
                db.rollback()
                errors.append({"line": line, "message": exc.message})
        audit(db, actor, "user.import", role, new={"created": len(created), "failed": len(errors)},
              ip=client_ip(request))
        db.commit()
        return {"created": created, "errors": errors}

    @router.get("/{user_id}")
    def detail(user_id: int, db: Session = Depends(get_db)) -> dict:
        return people.serialize_users(db, [people.get_member(db, user_id, role)])[0]

    @router.put("/{user_id}")
    def update(user_id: int, body: MemberUpdate, actor: User = Depends(require_admin),
               db: Session = Depends(get_db)) -> dict:
        user = people.get_member(db, user_id, role)
        people.update_account(db, actor, user, body.model_dump(exclude_unset=True))
        db.commit()
        return people.serialize_users(db, [user])[0]

    @router.delete("/{user_id}")
    def deactivate(user_id: int, actor: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
        """Deactivation keeps attendance history intact."""
        people.set_active(db, actor, people.get_member(db, user_id, role), False)
        db.commit()
        return {"message": "Account deactivated."}

    return router


routers = [build_router("students", STUDENT), build_router("faculty", FACULTY), build_router("staff", STAFF)]
