"""On the public server, strangers cannot use up our money."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress

import pytest
from sqlalchemy import func, select, text, update

from app import config, limits, papers
from app.models import Use
from tests.fakes import fake_embed, upload


@pytest.fixture
def two_each(monkeypatch):
    monkeypatch.setattr(config, "LIMITS", {"paper": (2, 3, 3), "request": (2, 3, 3)})


def test_at_home_there_is_no_limit(api):
    assert [upload(api).status_code for _ in range(4)] == [201] * 4


def test_a_person_can_upload_only_so_many_papers(api, two_each):
    assert [upload(api).status_code for _ in range(3)] == [201, 201, 429]
    assert "2 papers per person" in upload(api).json()["detail"]
    assert len(list(config.UPLOAD_DIR.glob("*"))) == 2  # the refused files are gone


def test_a_wrong_file_does_not_count(api, two_each):
    assert upload(api, b"just text", "a.pdf").status_code == 415
    assert [upload(api).status_code for _ in range(2)] == [201, 201]


def test_many_accounts_share_one_limit(api, two_each, sessions):
    with sessions() as db:
        for person in (1, 1, 2):
            limits.use(db, person, "request")
        with pytest.raises(limits.LimitReached, match="Many people"):
            limits.use(db, 2, "request")


def test_using_ai_is_counted(api, two_each):
    answers = [api.post("/search", json={"question": "premium"}).status_code for _ in range(3)]
    assert answers == [200, 200, 429]


def test_many_requests_at_the_same_moment_cannot_slip_through(api, two_each, sessions):
    def one(_):
        with sessions() as db:
            try:
                limits.use(db, 1, "request")
                return True
            except limits.LimitReached:
                return False

    with ThreadPoolExecutor(10) as pool:
        assert sum(pool.map(one, range(20))) == 2


def test_a_long_paper_is_refused(api, monkeypatch):
    monkeypatch.setattr(config, "MAX_PAGES", 1)
    monkeypatch.setattr("app.pages.count_pages", lambda path: 2)
    answer = upload(api)
    assert (answer.status_code, list(config.UPLOAD_DIR.glob("*"))) == (413, [])


def test_a_broken_paper_is_refused_when_pages_are_limited(api, monkeypatch):
    monkeypatch.setattr(config, "MAX_PAGES", 2)
    monkeypatch.setattr("app.pages.count_pages", lambda path: 0)
    assert (upload(api).status_code, list(config.UPLOAD_DIR.glob("*"))) == (415, [])


def spent(sessions):
    with sessions() as db:
        return db.scalar(select(func.coalesce(func.sum(Use.rupees), 0)))


def test_the_budget_stops_everybody_and_does_not_start_again_the_next_day(api, monkeypatch, sessions):
    monkeypatch.setattr(config, "LIMITS", {"paper": (9, 9, 9), "request": (9, 9, 9)})
    monkeypatch.setattr(config, "BUDGET", 0.5)
    assert [api.post("/search", json={"question": "premium"}).status_code for _ in range(3)] == [200, 200, 429]
    with sessions() as db:
        db.execute(update(Use).values(at=func.now() - text("interval '3 days'")))
        db.commit()
    answer = api.post("/search", json={"question": "premium"})
    assert (answer.status_code, "used up its credit" in answer.json()["detail"]) == (429, True)


def test_every_try_to_read_a_paper_is_paid(api, monkeypatch, sessions, sarvam):
    monkeypatch.setattr(config, "BUDGET", 2.2 / limits.FOR_YOUR_OWN_PAPERS)
    monkeypatch.setattr("app.papers.count_pages", lambda path: 1)
    monkeypatch.setattr("app.papers.read_text", lambda *_: 1 / 0)
    upload(api)
    for _ in range(3):  # the fields once for 1, and the text again and again for 0.5
        with sessions() as db, pytest.raises((ZeroDivisionError, limits.LimitReached)):
            papers.read(db, 1, 1, sarvam, fake_embed)
    assert spent(sessions) == 2


def test_many_payments_at_the_same_moment_stay_inside_the_budget(api, monkeypatch, sessions):
    monkeypatch.setattr(config, "BUDGET", 5 / limits.FOR_YOUR_OWN_PAPERS)

    def one(_):
        with sessions() as db, suppress(limits.LimitReached):
            limits.pay(db, 1, 1)

    with ThreadPoolExecutor(10) as pool:
        list(pool.map(one, range(20)))
    assert spent(sessions) == 5
