"""All scores in one table: reading, search, answers, drafts and safety.

Run: uv run --env-file .env python -m scripts.score            (about Rs. 1, half a minute)
     uv run --env-file .env python -m scripts.score --details  (also shows every paper and question)
"""

import sys
from concurrent.futures import ThreadPoolExecutor

from scripts import score_answers, score_drafts, score_reading, score_safety, score_search
from scripts.sample_papers import load_pages, load_readings
from scripts.scoring import table

PARTS = [score_reading, score_search, score_answers, score_drafts, score_safety]


def main() -> None:
    load_readings(), load_pages()  # first, so that the parts below do not read the same paper twice
    with ThreadPoolExecutor() as pool:  # most of the time is spent waiting for Sarvam
        results = list(pool.map(lambda part: part.score(), PARTS))
    for result in results:
        if lines := result.details if "--details" in sys.argv else result.problems:
            print(f"\n{result.title}", *lines, sep="\n  ")
    print(f"\n{table(results)}")
    if not all(row.good for result in results for row in result.rows):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
