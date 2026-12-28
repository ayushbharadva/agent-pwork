"""Sign up, sign in, and that nobody gets in without it."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import update

from app import config
from app.main import app
from app.models import Login, User
from tests.fakes import upload

ANNA = {"email": "anna@example.com", "password": "correct horse battery"}
OPEN = {"/health", "/register", "/login", "/logout", "/guest"}  # these work without a login
CLOSED = [(method, route.path) for route in app.routes if isinstance(route, APIRoute) and route.path not in OPEN for method in route.methods]


@pytest.fixture
def new_browser(api):
    """A browser without a cookie. It uses the same test database."""
    return lambda: TestClient(app)


@pytest.fixture
def anna(new_browser):
    browser = new_browser()
    assert browser.post("/register", json=ANNA).status_code == 201
    return browser


@pytest.mark.parametrize(("method", "path"), CLOSED)
def test_nothing_works_without_signing_in(new_browser, method, path):
    """A new address of the API is checked here by itself."""
    path = path.format(document_id=1, task_id=1, number=1, language="hi-IN")
    assert new_browser().request(method, path).status_code == 401
    wrong = new_browser()
    wrong.cookies.set("login", "a-guess")
    assert wrong.request(method, path).status_code == 401


def test_docker_can_ask_if_we_are_alive(new_browser):
    assert new_browser().get("/health").json() == {"ok": True}


def test_signing_up_signs_you_in(anna):
    assert anna.get("/me").json() == {"email": "anna@example.com"}


def test_user_a_cannot_open_the_paper_of_user_b(api, anna):
    number = upload(anna).json()["id"]
    assert anna.get(f"/documents/{number}").status_code == 200
    assert api.get(f"/documents/{number}").status_code == 404
    assert api.get(f"/documents/{number}/pages/1").status_code == 404
    assert api.post("/tasks", json={"document_id": number}).status_code == 404


def test_the_password_and_the_token_are_not_in_the_database(anna, sessions):
    with sessions() as db:
        (user,) = db.query(User).where(User.email == ANNA["email"])
        (login,) = db.query(Login).where(Login.user_id == user.id)
    assert user.password_hash.startswith("$argon2id$")
    assert ANNA["password"] not in user.password_hash
    assert login.token_hash != anna.cookies["login"]


def test_the_cookie_is_protected(new_browser, monkeypatch):
    monkeypatch.setattr(config, "HTTPS_ONLY", True)
    cookie = new_browser().post("/register", json=ANNA).headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "secure" in cookie


def test_an_email_has_one_account_also_in_capital_letters(anna, new_browser):
    again = new_browser().post("/register", json={**ANNA, "email": "ANNA@Example.com"})
    assert again.status_code == 409
    assert new_browser().post("/login", json={**ANNA, "email": "ANNA@Example.com"}).status_code == 200


@pytest.mark.parametrize("wrong", [{"email": "anna"}, {"password": "too short"}, {"password": "x" * 129}])
def test_bad_sign_ups_are_refused(new_browser, wrong):
    assert new_browser().post("/register", json=ANNA | wrong).status_code == 422


def test_a_wrong_email_and_a_wrong_password_look_the_same(anna, new_browser):
    wrong_password = new_browser().post("/login", json={**ANNA, "password": "something else"})
    wrong_email = new_browser().post("/login", json={**ANNA, "email": "nobody@example.com"})
    assert wrong_password.status_code == wrong_email.status_code == 401
    assert wrong_password.json() == wrong_email.json()


def test_an_account_without_a_password_cannot_sign_in(new_browser):
    assert new_browser().post("/login", json={"email": "me@example.com", "password": "-"}).status_code == 401


def test_five_wrong_passwords_lock_the_account_for_a_while(anna, new_browser, sessions):
    browser = new_browser()
    for _ in range(5):
        assert browser.post("/login", json={**ANNA, "password": "a wrong one"}).status_code == 401
    assert browser.post("/login", json=ANNA).status_code == 429  # even the right password
    assert anna.get("/me").status_code == 200  # who is signed in already stays signed in

    with sessions() as db:
        db.execute(update(User).values(locked_until=datetime.now(UTC) - timedelta(seconds=1)))
        db.commit()
    assert browser.post("/login", json=ANNA).status_code == 200


def test_after_signing_out_the_old_token_is_dead(anna, new_browser):
    copied = new_browser()
    copied.cookies.set("login", anna.cookies["login"])
    assert copied.get("/me").status_code == 200
    anna.post("/logout")
    assert "login" not in anna.cookies
    assert copied.get("/me").status_code == 401


def test_a_login_ends_after_a_while(anna, sessions):
    with sessions() as db:
        db.execute(update(Login).values(expires_at=datetime.now(UTC)))
        db.commit()
    assert anna.get("/me").status_code == 401
