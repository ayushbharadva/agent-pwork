"""Read every sample and compare the fields with samples/answers.json.

Costs about Rs. 6 (6 pages at Rs. 1 each).
Run: uv run --env-file .env python -m scripts.score_reading
"""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pydantic import ValidationError

from app.checker import fields_to_confirm
from app.policy import Policy
from app.reader import read_paper
from app.sarvam import get_client

SAMPLES = Path("samples")


def is_correct(answer: dict, name: str, value) -> bool:
    """Compare through Policy, so 9200 and 9200.0 count as the same premium."""
    try:
        return Policy(**{**answer, name: value}) == Policy(**answer)
    except ValidationError:
        return False


def main() -> None:
    client = get_client()
    answers = json.loads((SAMPLES / "answers.json").read_text())
    papers = [pair[version] for pair in answers.values() for version in ("old", "new")]
    total = correct = flagged = missed = 0

    # Most of the time is spent waiting for Sarvam, so read all papers at once.
    with ThreadPoolExecutor(max_workers=6) as pool:
        jobs = [pool.submit(read_paper, client, SAMPLES / paper["file"]) for paper in papers]

    for paper, job in zip(papers, jobs, strict=True):
        answer = paper["fields"]
        total += len(answer)
        try:
            fields = job.result()
        except (RuntimeError, TimeoutError) as error:
            print(f"{paper['file']:16} FAILED: {error}")
            continue

        reasons = fields_to_confirm(fields)
        good = [field.name for field in fields if is_correct(answer, field.name, field.value)]
        correct += len(good)
        flagged += len(reasons)
        print(f"{paper['file']:16} {len(good)} of {len(answer)} correct")
        for field in fields:
            if field.name not in good:
                print(f"    WRONG   {field.name}: read {field.value!r}, answer {answer[field.name]!r}")
                missed += field.name not in reasons
            if field.name in reasons:
                print(f"    CONFIRM {field.name}: {reasons[field.name]}")

    print(f"\nScore: {correct} of {total} correct ({correct / total:.0%})")
    print(f"You would be asked to confirm: {flagged}")
    print(f"Wrong but not flagged (must be 0): {missed}")


if __name__ == "__main__":
    main()
