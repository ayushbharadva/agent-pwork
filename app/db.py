"""The connection to PostgreSQL."""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app import config

engine = create_engine(config.DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """One session per request. If the request fails before commit, nothing is saved."""
    with SessionLocal() as session:
        yield session


def get_sessions() -> sessionmaker[Session]:
    """For the agent: each of its steps opens and closes its own session."""
    return SessionLocal
