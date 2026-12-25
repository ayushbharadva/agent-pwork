"""Ask 12 questions about the samples and check if the right paper comes first.

Run: uv run --env-file .env python -m scripts.score_search
"""

from app.embedder import as_question, embed
from app.search import by_meaning, by_words, search
from scripts.sample_papers import samples_in_database

# Question, and the papers that are a right answer.
QUESTIONS = [
    ("What discount did policy MH-4471 have last year?", {"motor_old"}),
    ("What did I pay for MH-4471 last time?", {"motor_old"}),
    ("How much is it to renew my car insurance?", {"motor_new"}),
    ("MH-4471", {"motor_old", "motor_new"}),
    ("HL-20815", {"health_old", "health_new"}),
    ("HM-3302", {"home_old", "home_new"}),
    ("renewal notice for my house", {"home_new"}),
    ("premium paid for the building", {"home_old"}),
    ("When does my medical cover end?", {"health_old", "health_new"}),
    ("family discount", {"health_old", "health_new"}),
    ("loyalty discount", {"home_old", "home_new"}),
    ("Who do I write to about my vehicle?", {"motor_old", "motor_new"}),
]


def main() -> None:
    question_vectors = embed([as_question(question) for question, _ in QUESTIONS])
    with samples_in_database() as (db, owner):
        ways = {
            "meaning": lambda question, vector: [chunk for chunk, _ in by_meaning(db, owner, vector)],
            "words": lambda question, vector: [chunk for chunk, _ in by_words(db, owner, question)],
            "both": lambda question, vector: search(db, owner, question, vector),
        }
        right = dict.fromkeys(ways, 0)
        for (question, wanted), vector in zip(QUESTIONS, question_vectors, strict=True):
            print(question)
            for way, find in ways.items():
                found = [chunk.document.filename for chunk in find(question, vector)]
                good = bool(found) and found[0] in wanted
                right[way] += good
                print(f"    {'ok   ' if good else 'WRONG'} {way:8} {', '.join(found[:3]) or 'nothing'}")

    print()
    for way, count in right.items():
        print(f"Right paper first, {way}: {count} of {len(QUESTIONS)}")


if __name__ == "__main__":
    main()
