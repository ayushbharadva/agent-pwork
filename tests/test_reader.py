"""These tests use a fake client, so they are fast and cost nothing."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.reader import build_schema, read_paper, tidy

PAPER = Path(__file__).parent.parent / "samples" / "motor_new.pdf"
RESULT = {
    "insurer": "Suraksha Motor Insurance",
    "policy_number": "MH-4471",
    "premium": 9200,
    "discount_percent": None,  # not found in the paper
    "expiry_date": "2027-01-12",
}
NOTES = {
    name: {"confidence": 0.95, "sources": [{"page_num": 1}]} for name in RESULT if name != "discount_percent"
} | {"discount_percent": {"confidence": 0, "sources": []}}


class FakeDocAI:
    def __init__(self, *statuses):
        self.statuses = list(statuses)

    def extract(self, **request):
        self.request = request
        return SimpleNamespace(job_id="job-1")

    def get_status(self, job_id):
        # The last status repeats, like a job that is stuck.
        status = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
        return SimpleNamespace(status=status)

    def get_results(self, job_id):
        return SimpleNamespace(result=RESULT, annotations=NOTES)


def read(*statuses, **options):
    doc_ai = FakeDocAI(*statuses)
    return doc_ai, read_paper(SimpleNamespace(doc_ai=doc_ai), PAPER, wait=0, **options)


def test_schema_asks_for_the_five_fields():
    fields = build_schema()["properties"]
    assert {name: field["type"] for name, field in fields.items()} == {
        "insurer": "string",
        "policy_number": "string",
        "premium": "number",
        "discount_percent": "number",
        "expiry_date": "string",
    }


def test_waits_for_the_job_and_returns_the_fields():
    doc_ai, fields = read("pending", "running", "completed")
    premium = next(field for field in fields if field.name == "premium")
    assert (premium.value, premium.confidence, premium.page) == (9200, 0.95, 1)
    assert json.loads(doc_ai.request["schema"]) == build_schema()


def test_a_field_not_in_the_paper_is_none():
    _, fields = read("completed")
    discount = next(field for field in fields if field.name == "discount_percent")
    assert (discount.value, discount.confidence, discount.page) == (None, 0.0, None)


def test_a_failed_job_raises():
    with pytest.raises(RuntimeError, match="ended as 'failed'"):
        read("failed")


def test_a_stuck_job_times_out():
    with pytest.raises(TimeoutError):
        read("running", timeout=0)


@pytest.mark.parametrize(
    ("read", "expected"),
    [
        ("Your policy HL-20815", "HL-20815"),
        ("Policy number: MH-4471", "MH-4471"),
        ("policy no. TW/88/20417", "TW/88/20417"),
        ("KF 2026 0338", "KF 2026 0338"),
        ("POLICY-77", "POLICY-77"),
        (None, None),
    ],
)
def test_words_before_the_policy_number_are_removed(read, expected):
    assert tidy("policy_number", read) == expected
