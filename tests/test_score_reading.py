import pytest

from scripts.score_reading import is_correct

ANSWER = {
    "insurer": "Suraksha Motor Insurance",
    "policy_number": "MH-4471",
    "premium": 9200,
    "discount_percent": 0,
    "expiry_date": "2027-01-12",
}


@pytest.mark.parametrize(
    ("name", "value", "expected"),
    [
        ("premium", 9200.0, True),
        ("premium", 450000, False),
        ("premium", None, False),
        ("expiry_date", "2027-01-13", False),
        ("policy_number", "MH-4417", False),
    ],
)
def test_is_correct(name, value, expected):
    assert is_correct(ANSWER, name, value) is expected
