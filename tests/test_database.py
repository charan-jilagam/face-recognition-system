"""Tests for app.database.db and app.database.models, using a temp SQLite file."""

from __future__ import annotations

import numpy as np
import pytest

from app.database.db import DatabaseError, get_connection, initialize_database
from app.database.models import (
    PersonNotFoundError,
    count_embeddings,
    get_all_embeddings,
    get_embeddings_for_person,
    get_or_create_person,
    get_person_by_code,
    insert_embedding,
    list_persons,
)


@pytest.fixture()
def db_path(tmp_path):
    path = tmp_path / "test_face_database.sqlite3"
    initialize_database(path)
    return path


def test_initialize_database_creates_tables(db_path):
    conn = get_connection(db_path)
    try:
        tables = {
            row["name"]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
    finally:
        conn.close()
    assert "persons" in tables
    assert "face_embeddings" in tables


def test_initialize_database_is_idempotent(db_path):
    # Calling it again should not raise or duplicate anything.
    initialize_database(db_path)
    initialize_database(db_path)


def test_get_or_create_person_creates_new(db_path):
    person = get_or_create_person("EMP001", "Charan", db_path=db_path)
    assert person.person_code == "EMP001"
    assert person.name == "Charan"
    assert person.id is not None


def test_get_or_create_person_returns_existing(db_path):
    first = get_or_create_person("EMP001", "Charan", db_path=db_path)
    second = get_or_create_person("EMP001", "Charan", db_path=db_path)
    assert first.id == second.id


def test_get_person_by_code_missing_returns_none(db_path):
    assert get_person_by_code("NOPE", db_path=db_path) is None


def test_list_persons_returns_all(db_path):
    get_or_create_person("EMP001", "Charan", db_path=db_path)
    get_or_create_person("EMP002", "Asha", db_path=db_path)
    persons = list_persons(db_path=db_path)
    codes = {p.person_code for p in persons}
    assert codes == {"EMP001", "EMP002"}


def test_insert_embedding_and_retrieve(db_path):
    person = get_or_create_person("EMP001", "Charan", db_path=db_path)
    embedding = np.random.default_rng(0).normal(size=512).astype(np.float32)
    insert_embedding(person.id, "front", embedding, "data/faces/EMP001/front.jpg", db_path=db_path)

    records = get_embeddings_for_person(person.id, db_path=db_path)
    assert len(records) == 1
    assert records[0].angle == "front"
    np.testing.assert_array_almost_equal(records[0].embedding, embedding, decimal=5)


def test_insert_embedding_invalid_person_raises(db_path):
    embedding = np.zeros(512, dtype=np.float32) + 1.0
    with pytest.raises(PersonNotFoundError):
        insert_embedding(99999, "front", embedding, "nowhere.jpg", db_path=db_path)


def test_insert_embedding_rejects_empty_array(db_path):
    person = get_or_create_person("EMP001", "Charan", db_path=db_path)
    with pytest.raises(DatabaseError):
        insert_embedding(person.id, "front", np.array([], dtype=np.float32), "x.jpg", db_path=db_path)


def test_get_all_embeddings_multiple_people(db_path):
    p1 = get_or_create_person("EMP001", "Charan", db_path=db_path)
    p2 = get_or_create_person("EMP002", "Asha", db_path=db_path)
    e1 = np.random.default_rng(1).normal(size=512).astype(np.float32)
    e2 = np.random.default_rng(2).normal(size=512).astype(np.float32)
    insert_embedding(p1.id, "front", e1, "a.jpg", db_path=db_path)
    insert_embedding(p2.id, "front", e2, "b.jpg", db_path=db_path)

    all_records = get_all_embeddings(db_path=db_path)
    assert len(all_records) == 2
    assert count_embeddings(db_path=db_path) == 2


def test_foreign_key_cascade_delete(db_path):
    person = get_or_create_person("EMP001", "Charan", db_path=db_path)
    embedding = np.random.default_rng(3).normal(size=512).astype(np.float32)
    insert_embedding(person.id, "front", embedding, "a.jpg", db_path=db_path)

    conn = get_connection(db_path)
    try:
        conn.execute("DELETE FROM persons WHERE id = ?", (person.id,))
        conn.commit()
        remaining = conn.execute("SELECT COUNT(*) AS n FROM face_embeddings").fetchone()["n"]
    finally:
        conn.close()
    assert remaining == 0
