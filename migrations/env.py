"""Alembic runs this file. It connects our table classes with the real database."""

from alembic import context
from sqlalchemy import create_engine, pool

from app import config
from app.models import Base


def run_migrations() -> None:
    # Tests pass their own database address. Otherwise we use the normal one.
    url = context.config.attributes.get("url") or config.DATABASE_URL
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()


run_migrations()
