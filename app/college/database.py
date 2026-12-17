"""SQLAlchemy engine/session handling on the same SQLite file the engine uses."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config as AlembicConfig
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app import config
from app.database.db import initialize_database


def database_url(db_path: Path | str | None = None) -> str:
    return f"sqlite:///{Path(db_path or config.DATABASE_PATH)}"


def make_engine(url: str) -> Engine:
    """Create an engine; SQLite gets foreign keys, WAL and a busy timeout."""
    is_sqlite = url.startswith("sqlite")
    engine = create_engine(url, connect_args={"timeout": 15, "check_same_thread": False} if is_sqlite else {})
    if is_sqlite:

        @event.listens_for(engine, "connect")
        def _pragmas(connection, _record) -> None:
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.close()

    return engine


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)


def run_migrations(db_path: Path | str | None = None) -> None:
    """Create the engine's original tables, then upgrade the application schema."""
    initialize_database(db_path)
    cfg = AlembicConfig()
    cfg.set_main_option("script_location", str(config.PROJECT_ROOT / "migrations"))
    cfg.attributes["url"] = database_url(db_path)
    command.upgrade(cfg, "head")
