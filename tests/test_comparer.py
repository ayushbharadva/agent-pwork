import json
from decimal import Decimal
from pathlib import Path

import pytest

from app.comparer import compare, rupees
from app.policy import Policy

ANSWERS = json.loads((Path(__file__).parent.parent / "samples" / "answers.json").read_text())


def pair(name, **new_values):
    old, new = ANSWERS[name]["old"]["fields"], ANSWERS[name]["new"]["fields"]
    return Policy(**old), Policy(**{**new, **new_values})


@pytest.mark.parametrize("name", ANSWERS)
def test_matches_the_answer_file(name):
    changes = compare(*pair(name))
    expected = ANSWERS[name]["changes"]
    assert changes.premium_change == expected["premium_change"]
    assert float(changes.premium_change_percent) == expected["premium_change_percent"]
    assert changes.discount_removed == expected["discount_removed"]


def test_motor_example_in_words():
    assert compare(*pair("motor")).lines() == [
        "Premium went up by ₹1,400 (17.9%): from ₹7,800 to ₹9,200",
        "Discount is missing: it was 20%, now it is not applied",
    ]


def test_a_round_percent_has_no_extra_zero():
    assert compare(*pair("health")).lines() == ["Premium went up by ₹1,450 (10%): from ₹14,500 to ₹15,950"]


def test_nothing_changed_needs_no_email():
    changes = compare(*pair("home"))
    assert changes.lines() == []
    assert not changes.worth_asking


def test_a_lower_premium_is_shown_but_needs_no_email():
    changes = compare(*pair("home", premium=4000))
    assert changes.lines() == ["Premium went down by ₹200 (4.8%): from ₹4,200 to ₹4,000"]
    assert not changes.worth_asking


def test_a_smaller_discount_is_worth_asking_about():
    changes = compare(*pair("home", discount_percent=5))
    assert changes.lines() == ["Discount changed: from 10% to 5%"]
    assert changes.worth_asking


def test_two_different_policies_are_refused():
    with pytest.raises(ValueError, match="two different policies"):
        compare(*pair("motor", policy_number="HL-20815"))


@pytest.mark.parametrize(
    ("amount", "text"),
    [("500", "₹500"), ("9200", "₹9,200"), ("125000", "₹1,25,000"), ("9200.5", "₹9,200.50"), ("9200.00", "₹9,200")],
)
def test_rupees(amount, text):
    assert rupees(Decimal(amount)) == text
