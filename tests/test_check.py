import pytest

from app import check
from app.reader import ReadField

VALUES = {
    "insurer": "Nilgiri Health Cover",
    "policy_number": "HL-20815",
    "premium": 15950,
    "discount_percent": 5,
    "expiry_date": "2027-02-28",
}


def fields(confidence=0.99, **changed):
    return [ReadField(name, changed.get(name, value), confidence, 1) for name, value in VALUES.items()]


def answers(*replies):
    """A fake user who gives these replies in order. A question too many fails the test."""
    replies = list(replies)
    return lambda question: replies.pop(0)


def test_sure_fields_ask_nothing():
    assert check.confirm(fields(), "p.pdf", answers()).premium == 15950


def test_a_typed_value_replaces_the_wrong_one():
    policy = check.confirm(fields(policy_number="Your policy HL-20815"), "p.pdf", answers("HL-20815"))
    assert policy.policy_number == "HL-20815"


def test_enter_keeps_the_value():
    assert check.confirm(fields(confidence=0.79), "p.pdf", answers("", "", "", "", "")).policy_number == "HL-20815"


def test_a_missing_value_is_asked_until_it_is_valid():
    policy = check.confirm(fields(premium=None), "p.pdf", answers("", "a lot", "15,950"))
    assert policy.premium == 15950


@pytest.mark.parametrize("bad_file", ["missing.pdf", "pyproject.toml"])
def test_a_bad_file_stops_before_any_paid_call(monkeypatch, bad_file):
    monkeypatch.setattr("sys.argv", ["check", bad_file, bad_file])
    monkeypatch.setattr(check, "run", lambda *_: pytest.fail("must not run"))
    with pytest.raises(SystemExit):
        check.main()
