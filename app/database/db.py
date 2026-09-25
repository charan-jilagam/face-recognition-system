"""SQLite connection handling and schema initialization.

Two tables:

persons
    id            INTEGER PRIMARY KEY
    person_code   TEXT UNIQUE NOT NULL   (e.g. "EMP001")
    name          TEXT NOT NULL
    created_at    TEXT NOT NULL          (ISO-8601 UTC)

face_embeddings
    id            INTEGER PRIMARY KEY
    person_id     INTEGER NOT NULL  REFERENCES persons(id) ON DELETE CASCADE
    angle         TEXT NOT NULL
    embedding     BLOB NOT NULL          (float32 numpy array, serialized)
    image_path    TEXT NOT NULL
    created_at    TEXT NOT NULL
"""

from __future__ import annotations

import logging
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app import config

logger = logging.getLogger(__name__)


class DatabaseError(RuntimeError):
    """Raised when the database cannot be opened, initialized, or queried."""


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS persons (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    person_code TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS face_embeddings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    person_id   INTEGER NOT NULL,
    angle       TEXT NOT NULL,
    embedding   BLOB NOT NULL,
    image_path  TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    FOREIGN KEY (person_id) REFERENCES persons (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_face_embeddings_person_id
    ON face_embeddings (person_id);
"""


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Open a SQLite connection with foreign keys enabled.

    Args:
        db_path: Optional override path (useful for tests, which typically
            pass ":memory:" or a temp file).

    Raises:
        DatabaseError: If the connection cannot be established.
    """
    path = str(db_path) if db_path is not None else str(config.DATABASE_PATH)
    try:
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path)
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.row_factory = sqlite3.Row
        return conn
    except sqlite3.Error as exc:
        raise DatabaseError(f"Failed to connect to database at '{path}': {exc}") from exc


def initialize_database(db_path: Path | str | None = None) -> None:
    """Create the schema if it does not already exist.

    Raises:
        DatabaseError: If schema creation fails.
    """
    try:
        with get_connection(db_path) as conn:
            conn.executescript(SCHEMA_SQL)
            conn.commit()
        logger.info("Database schema initialized successfully.")
    except sqlite3.Error as exc:
        raise DatabaseError(f"Failed to initialize database schema: {exc}") from exc


@contextmanager
def session(db_path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    """Context manager yielding a connection; commits on success, rolls back on error.

    Usage:
        with session() as conn:
            conn.execute(...)
    """
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
