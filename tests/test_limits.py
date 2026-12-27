"""On the public server, strangers cannot use up our money."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from app import config, limits
from tests.fakes import upload


@pytest.fixture
def two_each(monkeypatch):
    monkeypatch.setattr(config, "LIMITS", {"paper": (2, 3), "request": (2, 3)})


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
