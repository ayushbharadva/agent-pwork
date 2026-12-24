from datetime import date

import pytest
from pydantic import ValidationError

from app.policy import Policy

GOOD = {
    "insurer": "Suraksha Motor Insurance",
    "policy_number": "MH-4471",
    "premium": 9200,
    "discount_percent": 0,
    "expiry_date": "2027-01-12",
}


def test_good_data_is_accepted():
    policy = Policy(**GOOD)
    assert policy.premium == 9200
    assert policy.expiry_date == date(2027, 1, 12)  # the text became a real date


@pytest.mark.parametrize(
    ("field", "wrong_value"),
    [
        ("insurer", "  "),
        ("policy_number", None),
        ("premium", "nine thousand"),
        ("premium", -5),
        ("discount_percent", 120),
        ("expiry_date", "31 Feb 2027"),
    ],
)
def test_wrong_data_is_rejected(field, wrong_value):
    with pytest.raises(ValidationError) as error:
        Policy(**{**GOOD, field: wrong_value})
    assert error.value.errors()[0]["loc"] == (field,)


def test_a_missing_field_is_rejected():
    with pytest.raises(ValidationError):
        Policy(**{name: value for name, value in GOOD.items() if name != "premium"})
