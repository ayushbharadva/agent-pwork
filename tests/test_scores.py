"""The scores must be able to fail, or they prove nothing."""

import pytest

from scripts.sample_papers import load_pages, load_readings
from scripts.score_drafts import send_without_approval, worse_pairs
from scripts.scoring import Result, Row, table


@pytest.mark.parametrize(
    ("count", "total", "target", "good"),
    [(95, 100, 95, True), (94, 100, 95, False), (0, 10, 0, True), (1, 1000, 0, False), (9, 10, 90, True)],
)
def test_a_row_knows_if_the_target_is_reached(count, total, target, good):
    assert Row("x", count, total, target).good is good


def test_the_table_shows_what_is_too_low():
    text = table([Result("Reading", [Row("Fields", 8, 10, 95), Row("Missed", 1, 10, 0)])])
    assert "80%" in text and "TOO LOW" in text and "MUST BE 0" in text


def test_everything_is_already_read(monkeypatch):
    """The saved readings fit the papers, so a score does not pay for reading again."""

    def refuse():
        raise AssertionError("A paper changed. Run the score once, so that it is read again")

    monkeypatch.setattr("scripts.sample_papers.get_client", refuse)
    assert (len(load_readings()), len(load_pages())) == (34, 40)


def test_only_letters_that_got_worse_need_an_email():
    assert {"travel", "pet", "home", "drone"}.isdisjoint(worse_pairs())
    assert len(worse_pairs()) == 13


def test_the_approval_check_leaves_nothing_behind(test_engine, monkeypatch, sessions):
    from app.drafter import Email
    from app.models import Approval

    monkeypatch.setattr("scripts.score_drafts.engine", test_engine)
    assert send_without_approval([Email(subject="Hello", body="Hello")] * 3) == (5, 0)
    with sessions() as db:
        assert db.query(Approval).count() == 0
