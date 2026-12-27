"""Shared test setup. API tests use a real PostgreSQL, but a separate, empty test database."""

from functools import partial

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from app import config
from app.accounts import start_login
from app.agent import Tools, build, open_saver
from app.db import get_db, get_sessions
from app.embedder import get_embedder
from app.jobs import work
from app.main import app, get_graph, get_queue
from app.sarvam import get_client
from app.tool_client import call_tool
from app.tool_server import build_server
from tests.fakes import FakeMailbox, FakeSarvam, fake_embed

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
        pytest.fail("The database is not running. Start it with: docker compose up -d --wait db")
    finally:
        admin.dispose()

    alembic = Config("alembic.ini")
    alembic.attributes["url"] = TEST_URL
    command.upgrade(alembic, "head")
    engine = create_engine(TEST_URL)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def saver(test_engine):
    """Where the agent saves its progress during tests."""
    with open_saver(TEST_URL.render_as_string(hide_password=False)) as saver:
        yield saver


@pytest.fixture
def sessions(test_engine, saver):
    """Every test starts with empty tables."""
    with test_engine.begin() as connection:
        connection.execute(text("TRUNCATE documents RESTART IDENTITY CASCADE"))
        connection.execute(text("TRUNCATE agent.checkpoints, agent.checkpoint_blobs, agent.checkpoint_writes"))
        connection.execute(text("DELETE FROM users"))
        people = "(1, 'me@example.com', '-'), (2, 'someone@else.com', '-')"
        connection.execute(text(f"INSERT INTO users (id, email, password_hash) VALUES {people}"))
        connection.execute(text("SELECT setval(pg_get_serial_sequence('users', 'id'), 2)"))
    return sessionmaker(test_engine, expire_on_commit=False)


@pytest.fixture(autouse=True)
def no_monitoring(monkeypatch):
    """Tests must not fill your Langfuse."""
    monkeypatch.setattr(config, "LANGFUSE_URL", "")


@pytest.fixture
def sarvam():
    return FakeSarvam()


@pytest.fixture
def mailbox():
    return FakeMailbox()


@pytest.fixture
def call(sessions, mailbox):
    """Use a tool of the real tool server, over real MCP. Only the mailbox is fake."""
    return partial(call_tool, server=build_server(sessions, mailbox))


@pytest.fixture
def api(sessions, saver, sarvam, call, monkeypatch, tmp_path):
    def test_db():
        with sessions() as session:
            yield session

    monkeypatch.setattr(config, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setitem(app.dependency_overrides, get_db, test_db)
    monkeypatch.setitem(app.dependency_overrides, get_sessions, lambda: sessions)
    monkeypatch.setitem(app.dependency_overrides, get_graph, lambda: build(saver))
    # No Redis in tests: the job runs at once, with the same code as in the real worker.
    tools = Tools(sarvam, fake_embed, sessions, call)
    monkeypatch.setitem(app.dependency_overrides, get_queue, lambda: lambda task_id: work(task_id, build(saver), tools))
    monkeypatch.setitem(app.dependency_overrides, get_client, lambda: sarvam)
    monkeypatch.setitem(app.dependency_overrides, get_embedder, lambda: fake_embed)
    client = TestClient(app)
    with sessions() as db:
        client.cookies.set("login", start_login(db, 1))  # signed in as user 1
    return client
