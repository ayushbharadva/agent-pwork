"""Ask real questions about the samples and check each answer and its source.

Run: uv run --env-file .env python -m scripts.score_answers
"""

from concurrent.futures import ThreadPoolExecutor

from app.answerer import NOT_FOUND, AnswerError, answer_question
from app.embedder import as_question, embed
from app.sarvam import get_client
from app.search import search
from scripts.sample_papers import samples_in_database

# Question, texts that must be in the answer, and papers that prove it. No papers means "not found" is right.
QUESTIONS = [
    ("When does my motor policy end?", ["12 Jan 2027"], {"motor_old", "motor_new"}),
    ("When does my policy end?", ["12 Jan 2027", "28 Feb 2027", "31 Mar 2027"], None),
    ("What discount did policy MH-4471 have last year?", ["20%"], {"motor_old"}),
    ("What discount did MH-4471 have last year?", ["20%"], {"motor_old"}),
    ("What was my car premium last year?", ["7,800"], {"motor_old"}),
    ("How much will it cost to renew my car insurance?", ["9,200"], {"motor_new"}),
    ("What is the sum insured on my health policy?", ["5,00,000"], {"health_old", "health_new"}),
    ("Which email do I write to about my home insurance?", ["support@gharonda-home.example"], {"home_old", "home_new"}),
    ("What did I pay for HL-20815 before the renewal?", ["14,500"], {"health_old"}),
    ("When does my life insurance end?", [], set()),
    ("What is the number plate of my car?", [], set()),
    ("What is the premium of policy MH-9999?", [], set()),
]


def main() -> None:
    client = get_client()
    vectors = embed([as_question(question) for question, _, _ in QUESTIONS])
    with samples_in_database() as (db, owner):
        found = [search(db, owner, question, vector) for (question, _, _), vector in zip(QUESTIONS, vectors, strict=True)]

        def ask(number: int):
            try:
                return answer_question(client, QUESTIONS[number][0], found[number])
            except AnswerError as error:
                return f"FAILED: {error}", []

        with ThreadPoolExecutor(max_workers=5) as pool:
            replies = list(pool.map(ask, range(len(QUESTIONS))))

        right = 0
        for (question, texts, papers), (answer, sources) in zip(QUESTIONS, replies, strict=True):
            names = {chunk.document.filename for chunk in sources}
            if papers == set():
                good = answer == NOT_FOUND
            else:
                good = all(text in answer for text in texts) and bool(names) and (papers is None or names <= papers)
            right += good
            print(f"{'ok   ' if good else 'WRONG'} {question}\n      {answer}")
            print(f"      from: {', '.join(f'{chunk.document.filename} page {chunk.page}' for chunk in sources) or '-'}")
        print(f"\nScore: {right} of {len(QUESTIONS)}")


if __name__ == "__main__":
    main()
