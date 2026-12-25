"""Shared test setup. API tests use a real PostgreSQL, but a separate, empty test database."""

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from app import config

TEST_URL = make_url(config.DATABASE_URL).set(database="pwork_test")


@pytest.fixture(scope="session")
def test_engine():
    """Create the test database once and build its tables with Alembic."""
    admin = create_engine(config.DATABASE_URL, isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as connection:
            if not connection.scalar(text("SELECT 1 FROM pg_database WHERE datname = 'pwork_test'")):
                connection.execute(text("CREATE DATABASE pwork_test"))
    except OperationalError:
        pytest.fail("The database is not running. Start it with: docker compose up -d --wait")
    finally:
        admin.dispose()

    alembic = Config("alembic.ini")
    alembic.attributes["url"] = TEST_URL
    command.upgrade(alembic, "head")
    engine = create_engine(TEST_URL)
    yield engine
    engine.dispose()


@pytest.fixture
def sessions(test_engine):
    """Every test starts with empty tables."""
    with test_engine.begin() as connection:
        connection.execute(text("TRUNCATE documents RESTART IDENTITY CASCADE"))
        connection.execute(text("DELETE FROM users WHERE id > 1"))
        connection.execute(text("INSERT INTO users (id, email) VALUES (2, 'someone@else')"))
    return sessionmaker(test_engine, expire_on_commit=False)
