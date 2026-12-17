"""Alembic environment. Manages application tables only, never the engine's."""

from alembic import context

from app.college.database import database_url, make_engine
from app.college.models import ENGINE_TABLES, Base


def include_object(obj, name, type_, reflected, compare_to):
    return not (type_ == "table" and name in ENGINE_TABLES)


url = context.config.attributes.get("url") or database_url()
engine = make_engine(url)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, include_object=include_object,
                      render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
