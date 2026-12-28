"""Trying pwork without an account."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import config
from app.main import app
from app.models import User
from tests.fakes import upload

ANNA = {"email": "anna@example.com", "password": "correct horse battery"}


@pytest.fixture
def guest(api):
    browser = TestClient(app)
    answer = browser.post("/guest")
    assert (answer.status_code, answer.json()) == (201, {"email": None})
    return browser


def test_a_guest_can_try_the_sample(guest, api):
    paper = upload(guest, name="motor_new.pdf").json()["id"]
    task = guest.post("/tasks", json={"document_id": paper}).json()
    assert task["question"]["id"] == "old_paper"
    assert api.get(f"/tasks/{task['id']}").status_code == 404  # still only theirs


def test_a_guest_cannot_upload_a_private_paper(guest):
    answer = upload(guest, name="home_old.pdf")
    assert (answer.status_code, "free account" in answer.json()["detail"]) == (403, True)
    assert list(config.UPLOAD_DIR.glob("*")) == []


def test_a_guest_keeps_the_letter_after_signing_up(guest):
    upload(guest, name="motor_new.pdf")
    guest.post("/tasks", json={"document_id": 1})
    assert guest.post("/register", json=ANNA).json() == {"email": "anna@example.com"}
    assert len(guest.get("/tasks").json()) == 1
    assert upload(guest, name="home_old.pdf").status_code == 201

    later = TestClient(app)
    assert later.post("/login", json=ANNA).status_code == 200
    assert len(later.get("/tasks").json()) == 1


def test_a_taken_email_does_not_change_the_guest(guest):
    TestClient(app).post("/register", json=ANNA)
    assert guest.post("/register", json=ANNA).status_code == 409
    assert guest.get("/me").json() == {"email": None}


def test_signing_up_again_never_changes_an_account(guest):
    guest.post("/register", json=ANNA)
    guest.post("/register", json=ANNA | {"email": "second@example.com"})
    assert TestClient(app).post("/login", json=ANNA).status_code == 200


def test_nobody_can_sign_in_as_a_guest(guest):
    for email in ("", "None", "null"):
        for password in ("", "None"):
            assert TestClient(app).post("/login", json={"email": email, "password": password}).status_code == 401


def test_guests_count_for_the_limit_of_a_connection(api, monkeypatch, sessions):
    monkeypatch.setattr(config, "LIMITS", {**config.LIMITS, "sample": (40, 3, 90)})
    browser = TestClient(app, headers={"X-Visitor": "10.0.0.1"})
    assert [browser.post("/guest").status_code for _ in range(4)] == [201, 201, 201, 429]
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(User).where(User.email.is_(None))) == 3
