"""Ask real questions about the samples and check each answer and its source.

Run: uv run --env-file .env python -m scripts.score_answers
"""

from concurrent.futures import ThreadPoolExecutor

from app.answerer import NOT_FOUND, AnswerError, answer_question
from app.embedder import as_question, embed
from app.sarvam import get_client
from app.search import search
from scripts.sample_papers import samples_in_database
from scripts.score_search import both
from scripts.scoring import Result, Row, show

# Question, texts that must be in the answer, and papers that prove it. No papers means "not found" is right.
QUESTIONS = [
    ("When does my motor policy end?", ["12 Jan 2027"], both("motor")),
    ("What discount did policy MH-4471 have last year?", ["20%"], {"motor_old"}),
    ("What discount did MH-4471 have last year?", ["20%"], {"motor_old"}),
    ("What was my car premium last year?", ["7,800"], {"motor_old"}),
    ("How much will it cost to renew my car insurance?", ["9,200"], {"motor_new"}),
    ("What is the sum insured on my health policy?", ["5,00,000"], both("health")),
    ("Which email do I write to about my home insurance?", ["support@gharonda-home.example"], both("home")),
    ("What did I pay for HL-20815 before the renewal?", ["14,500"], {"health_old"}),
    ("When does my scooter policy end?", ["05/04/2027"], both("scooter")),
    ("What will the insurance of my shop cost next year?", ["1,24,000"], {"shop_new"}),
    ("Which discount did my solar panel policy have last year?", ["8%"], {"solar_old"}),
    ("What is the policy number for my dog?", ["PET-0093"], both("pet")),
    ("How much did I pay for the crop insurance?", ["3,245.50"], {"crop_old"}),
    ("What is the insured value of my bicycle?", ["18,500"], both("cycle")),
    ("When does my life insurance end?", [], set()),
    ("What is the number plate of my car?", [], set()),
    ("What is the premium of policy MH-9999?", [], set()),
    ("Does my travel policy pay for lost luggage?", [], set()),
]


def score() -> Result:
    result = Result("Answers")
    client = get_client()
    vectors = embed([as_question(question) for question, _, _ in QUESTIONS])
    with samples_in_database() as (db, owner):
        found = [search(db, owner, row[0], vector) for row, vector in zip(QUESTIONS, vectors, strict=True)]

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
            if papers:
                good = all(text in answer for text in texts) and bool(names) and names <= papers
            else:
                good = answer == NOT_FOUND
            right += good
            result.add(good, f"{question} {answer} From: {', '.join(sorted(names)) or '-'}")
    result.rows = [Row("Right answer with the right source", right, len(QUESTIONS), 90)]
    return result


if __name__ == "__main__":
    show(score())
