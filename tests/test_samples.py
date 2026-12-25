import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.comparer import compare
from app.policy import Policy
from scripts.make_samples import file_name, make_pdf
from scripts.sample_pairs import PAIRS, TRICKS

SAMPLES = Path(__file__).parent.parent / "samples"
ANSWERS = json.loads((SAMPLES / "answers.json").read_text())


def test_there_are_40_papers_and_no_others():
    by_name = {pair["name"]: pair for pair in PAIRS}
    listed = {ANSWERS[name][version]["file"] for name in by_name for version in ("old", "new")}
    listed |= {file_name(by_name[name], "trick") for name, *_ in TRICKS}
    assert listed == {file.name for file in SAMPLES.iterdir() if file.suffix in (".pdf", ".jpg")}
    assert (len(listed), len(TRICKS)) == (40, 6)


def test_the_files_match_the_facts():
    """If this fails, run: uv run python -m scripts.make_samples"""
    for pair in PAIRS:
        for version in ("old", "new"):
            if not pair.get("photo"):  # a photo can differ a little between versions of the image library
                assert (SAMPLES / file_name(pair, version)).read_bytes() == make_pdf(pair, version)


@pytest.mark.parametrize("name", ANSWERS)
def test_every_answer_is_possible_and_python_finds_the_same_change(name):
    old, new = (Policy(**ANSWERS[name][version]["fields"]) for version in ("old", "new"))
    changes, expected = compare(old, new), ANSWERS[name]["changes"]
    assert changes.premium_change == Decimal(str(expected["premium_change"]))
    assert float(changes.premium_change_percent) == expected["premium_change_percent"]
    assert changes.discount_removed == expected["discount_removed"]


def test_the_plan_example_is_in_the_samples():
    assert ANSWERS["motor"]["new"]["fields"]["expiry_date"] == date(2027, 1, 12).isoformat()
    assert ANSWERS["motor"]["changes"] == {
        "premium_change": 1400,
        "premium_change_percent": 17.9,
        "discount_removed": True,
    }
