import json
from pathlib import Path

SAMPLES = Path(__file__).parent.parent / "samples"
ANSWERS = json.loads((SAMPLES / "answers.json").read_text())
FIELDS = {"insurer", "policy_number", "premium", "discount_percent", "expiry_date"}


def test_every_pdf_has_an_answer():
    listed = {pair[version]["file"] for pair in ANSWERS.values() for version in ("old", "new")}
    assert listed | {"motor_trick.pdf"} == {pdf.name for pdf in SAMPLES.glob("*.pdf")}
    assert len(listed) == 6


def test_every_answer_has_all_five_fields():
    for pair in ANSWERS.values():
        for version in ("old", "new"):
            assert set(pair[version]["fields"]) == FIELDS


def test_the_plan_example_is_in_the_samples():
    assert ANSWERS["motor"]["changes"] == {
        "premium_change": 1400,
        "premium_change_percent": 17.9,
        "discount_removed": True,
    }
