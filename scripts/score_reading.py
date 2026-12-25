"""Compare what Sarvam read with samples/answers.json.

Uses the saved readings, so it is free. Delete samples/readings.json to read everything again (about Rs. 40).
Run: uv run --env-file .env python -m scripts.score_reading
"""

from pydantic import ValidationError

from app.checker import CONFIDENCE_LIMIT, fields_to_confirm
from app.policy import Policy
from scripts.sample_papers import load_answers, load_readings
from scripts.scoring import Result, Row, show


def is_correct(answer: dict, name: str, value) -> bool:
    """Compare through Policy, so 9200 and 9200.0 count as the same premium."""
    try:
        return Policy(**{**answer, name: value}) == Policy(**answer)
    except ValidationError:
        return False


def count(limit: float) -> tuple[int, int]:
    """With this limit: how many fields we ask you about, and how many mistakes we do not notice."""
    asked = missed = 0
    answers = load_answers()
    for paper, fields in load_readings().items():
        reasons = fields_to_confirm(fields, limit)
        asked += len(reasons)
        missed += sum(not is_correct(answers[paper], f.name, f.value) and f.name not in reasons for f in fields)
    return asked, missed


def score() -> Result:
    result = Result("Reading")
    total = correct = 0
    answers = load_answers()
    for paper, fields in load_readings().items():
        reasons = fields_to_confirm(fields)
        for field in fields:
            total += 1
            right = is_correct(answers[paper], field.name, field.value)
            correct += right
            text = f"{paper} {field.name}: {field.value!r}, {field.confidence:.0%} sure"
            text += "" if right else f", but it is {answers[paper][field.name]!r}"
            result.add(right, text + (f". We ask you: {reasons[field.name]}" if field.name in reasons else ""))
    asked, missed = count(CONFIDENCE_LIMIT)
    result.rows = [
        Row("Fields read correctly", correct, total, 95),
        Row("Mistakes that we do not notice", missed, total, 0),
    ]
    result.details.append(f"We ask you to confirm {asked} of {total} fields")
    return result


if __name__ == "__main__":
    show(score())
    print("\nLimit   we ask you   mistakes we miss")
    for percent in (50, 70, 80, 85, 90, 95, 98):
        print("{:4}%   {:10}   {:16}".format(percent, *count(percent / 100)))
