from app.checker import fields_to_confirm
from app.reader import ReadField

VALUES = {
    "insurer": "Suraksha Motor Insurance",
    "policy_number": "MH-4471",
    "premium": 9200,
    "discount_percent": 0,
    "expiry_date": "2027-01-12",
}


def fields(name=None, value=None, confidence=0.99):
    """Five good fields, with one of them changed."""
    return [ReadField(n, value, confidence, 1) if n == name else ReadField(n, v, 0.99, 1) for n, v in VALUES.items()]


def test_nothing_to_confirm_when_all_is_good():
    assert fields_to_confirm(fields()) == {}


def test_low_confidence_is_flagged():
    assert fields_to_confirm(fields("discount_percent", 0, 0.79)) == {"discount_percent": "only 79% sure"}


def test_exactly_at_the_limit_is_accepted():
    assert fields_to_confirm(fields("premium", 9200, 0.90)) == {}


def test_missing_value_is_flagged():
    assert fields_to_confirm(fields("premium", None, 0.0)) == {"premium": "not found in the paper"}


def test_extra_words_in_the_policy_number_are_flagged():
    result = fields_to_confirm(fields("policy_number", "Your policy HL-20815", 0.99))
    assert result == {"policy_number": "may include extra words"}


def test_impossible_value_is_flagged_even_when_the_ai_is_sure():
    assert fields_to_confirm(fields("premium", -5, 0.99)) == {"premium": "not a valid value"}
