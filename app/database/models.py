"""Data access layer: typed records + CRUD helpers for persons and embeddings.

Embeddings are stored as float32 BLOBs (see app.utils.similarity for the
serialize/deserialize helpers) which is a compact, efficient, and
SQLite-native way to persist fixed-length numpy vectors.
"""

from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import numpy as np

from app.database.db import DatabaseError, get_connection
from app.utils.similarity import deserialize_embedding, serialize_embedding

logger = logging.getLogger(__name__)


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class Person:
    id: int
    person_code: str
    name: str
    created_at: str


@dataclass(frozen=True)
class FaceEmbeddingRecord:
    id: int
    person_id: int
    angle: str
    embedding: np.ndarray
    image_path: str
    created_at: str


class PersonAlreadyExistsError(DatabaseError):
    """Raised when attempting to create a person_code that already exists."""


class PersonNotFoundError(DatabaseError):
    """Raised when a referenced person_code/id does not exist."""


# ---------------------------------------------------------------------------
# Persons
# ---------------------------------------------------------------------------


def get_or_create_person(
    person_code: str,
    name: str,
    db_path: Optional[Path | str] = None,
) -> Person:
    """Fetch an existing person by code, or create one if it does not exist.

    Raises:
        DatabaseError: On unexpected database failures.
    """
    try:
        conn = get_connection(db_path)
        try:
            row = conn.execute(
                "SELECT id, person_code, name, created_at FROM persons WHERE person_code = ?",
                (person_code,),
            ).fetchone()
            if row is not None:
                return Person(**dict(row))

            created_at = _utcnow_iso()
            cursor = conn.execute(
                "INSERT INTO persons (person_code, name, created_at) VALUES (?, ?, ?)",
                (person_code, name, created_at),
            )
            conn.commit()
            return Person(id=cursor.lastrowid, person_code=person_code, name=name, created_at=created_at)
        finally:
            conn.close()
    except sqlite3.Error as exc:
        raise DatabaseError(f"Failed to get_or_create_person('{person_code}'): {exc}") from exc


def get_person_by_code(person_code: str, db_path: Optional[Path | str] = None) -> Optional[Person]:
    try:
        conn = get_connection(db_path)
        try:
            row = conn.execute(
                "SELECT id, person_code, name, created_at FROM persons WHERE person_code = ?",
                (person_code,),
            ).fetchone()
            return Person(**dict(row)) if row is not None else None
        finally:
            conn.close()
    except sqlite3.Error as exc:
        raise DatabaseError(f"Failed to fetch person '{person_code}': {exc}") from exc


def list_persons(db_path: Optional[Path | str] = None) -> list[Person]:
    try:
        conn = get_connection(db_path)
        try:
            rows = conn.execute(
                "SELECT id, person_code, name, created_at FROM persons ORDER BY name"
            ).fetchall()
            return [Person(**dict(row)) for row in rows]
        finally:
            conn.close()
    except sqlite3.Error as exc:
        raise DatabaseError(f"Failed to list persons: {exc}") from exc


# ---------------------------------------------------------------------------
# Face embeddings
# ---------------------------------------------------------------------------


def insert_embedding(
    person_id: int,
    angle: str,
    embedding: np.ndarray,
    image_path: str,
    db_path: Optional[Path | str] = None,
) -> int:
    """Insert a single face embedding for a person.

    Raises:
        DatabaseError: If the insert fails (e.g. invalid person_id, invalid
            embedding, or a lower-level SQLite error).
    """
    if embedding is None or embedding.size == 0:
        raise DatabaseError("Cannot insert an empty/invalid embedding.")

    try:
        blob = serialize_embedding(embedding)
    except Exception as exc:  # noqa: BLE001 - re-raised as DatabaseError for callers
        raise DatabaseError(f"Failed to serialize embedding: {exc}") from exc

    try:
        conn = get_connection(db_path)
        try:
            cursor = conn.execute(
                """
                INSERT INTO face_embeddings (person_id, angle, embedding, image_path, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (person_id, angle, blob, image_path, _utcnow_iso()),
            )
            conn.commit()
            return cursor.lastrowid
        finally:
            conn.close()
    except sqlite3.IntegrityError as exc:
        raise PersonNotFoundError(f"person_id {person_id} does not exist: {exc}") from exc
    except sqlite3.Error as exc:
        raise DatabaseError(f"Failed to insert embedding for person_id {person_id}: {exc}") from exc


def get_all_embeddings(db_path: Optional[Path | str] = None) -> list[FaceEmbeddingRecord]:
    """Load every stored embedding, joined implicitly by person_id.

    Used by the recognition pipeline. For very large databases this should
    be replaced by an approximate nearest-neighbour index (see README.md,
    "How to later add FAISS"), but a full scan is fine for the initial
    embedding-based implementation.
    """
    try:
        conn = get_connection(db_path)
        try:
            rows = conn.execute(
                """
                SELECT id, person_id, angle, embedding, image_path, created_at
                FROM face_embeddings
                """
            ).fetchall()
            records = []
            for row in rows:
                data = dict(row)
                data["embedding"] = deserialize_embedding(data["embedding"])
                records.append(FaceEmbeddingRecord(**data))
            return records
        finally:
            conn.close()
    except sqlite3.Error as exc:
        raise DatabaseError(f"Failed to load embeddings: {exc}") from exc


def get_embeddings_for_person(
    person_id: int, db_path: Optional[Path | str] = None
) -> list[FaceEmbeddingRecord]:
    try:
        conn = get_connection(db_path)
        try:
            rows = conn.execute(
                """
                SELECT id, person_id, angle, embedding, image_path, created_at
                FROM face_embeddings WHERE person_id = ?
                """,
                (person_id,),
            ).fetchall()
            records = []
            for row in rows:
                data = dict(row)
                data["embedding"] = deserialize_embedding(data["embedding"])
                records.append(FaceEmbeddingRecord(**data))
            return records
        finally:
            conn.close()
    except sqlite3.Error as exc:
        raise DatabaseError(f"Failed to load embeddings for person_id {person_id}: {exc}") from exc


def delete_person(person_id: int, db_path: Optional[Path | str] = None) -> bool:
    """Delete a person and (via ON DELETE CASCADE) all of their embeddings.

    Returns:
        True if a person was deleted, False if person_id did not exist.

    Raises:
        DatabaseError: On unexpected database failures.
    """
    try:
        conn = get_connection(db_path)
        try:
            cursor = conn.execute("DELETE FROM persons WHERE id = ?", (person_id,))
            conn.commit()
            return cursor.rowcount > 0
        finally:
            conn.close()
    except sqlite3.Error as exc:
        raise DatabaseError(f"Failed to delete person_id {person_id}: {exc}") from exc


def delete_embedding(embedding_id: int, db_path: Optional[Path | str] = None) -> bool:
    """Delete a single embedding (e.g. to remove one bad enrollment image).

    Returns:
        True if an embedding was deleted, False if embedding_id did not exist.

    Raises:
        DatabaseError: On unexpected database failures.
    """
    try:
        conn = get_connection(db_path)
        try:
            cursor = conn.execute("DELETE FROM face_embeddings WHERE id = ?", (embedding_id,))
            conn.commit()
            return cursor.rowcount > 0
        finally:
            conn.close()
    except sqlite3.Error as exc:
        raise DatabaseError(f"Failed to delete embedding_id {embedding_id}: {exc}") from exc


def count_embeddings(db_path: Optional[Path | str] = None) -> int:
    try:
        conn = get_connection(db_path)
        try:
            row = conn.execute("SELECT COUNT(*) AS n FROM face_embeddings").fetchone()
            return int(row["n"])
        finally:
            conn.close()
    except sqlite3.Error as exc:
        raise DatabaseError(f"Failed to count embeddings: {exc}") from exc
