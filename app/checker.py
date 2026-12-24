"""Decide which fields you must confirm before we trust them."""

from pydantic import ValidationError

from app.policy import Policy
from app.reader import ReadField

CONFIDENCE_LIMIT = 0.90  # a starting value; we tune it with real scores in Phase 8


def fields_to_confirm(fields: list[ReadField], limit: float = CONFIDENCE_LIMIT) -> dict[str, str]:
    """Return {field name: reason} for every field that needs a human look."""
    invalid = invalid_fields(fields)
    reasons = {}
    for field in fields:
        if field.value is None:
            reasons[field.name] = "not found in the paper"
        elif field.name in invalid:
            reasons[field.name] = "not a valid value"
        elif field.name == "policy_number" and " " in str(field.value).strip():
            # Seen in testing: "Your policy HL-20815", read with high confidence.
            reasons[field.name] = "may include extra words"
        elif field.confidence < limit:
            reasons[field.name] = f"only {field.confidence:.0%} sure"
    return reasons


def invalid_fields(fields: list[ReadField]) -> set[str]:
    try:
        Policy(**{field.name: field.value for field in fields})
    except ValidationError as error:
        return {str(problem["loc"][0]) for problem in error.errors()}
    return set()
