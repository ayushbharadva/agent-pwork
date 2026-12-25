"""Ask 50 questions about the samples and check if search finds the right paper.

Run: uv run --env-file .env python -m scripts.score_search
"""

from app.embedder import as_question, embed
from app.search import by_meaning, by_words, search
from scripts.sample_papers import samples_in_database
from scripts.scoring import Result, Row, show


def both(name: str) -> set[str]:
    return {f"{name}_old", f"{name}_new"}


# Question, and the papers that are a right answer.
QUESTIONS = [
    ("What discount did policy MH-4471 have last year?", {"motor_old"}),
    ("What did I pay for MH-4471 last time?", {"motor_old"}),
    ("How much is it to renew my car insurance?", {"motor_new"}),
    ("MH-4471", both("motor")),
    ("HL-20815", both("health")),
    ("HM-3302", both("home")),
    ("renewal notice for my house", {"home_new"}),
    ("premium paid for the building", {"home_old"}),
    ("When does my medical cover end?", both("health")),
    ("family discount", both("health")),
    ("loyalty discount", both("home")),
    ("Who do I write to about my car?", both("motor")),
    ("TW/88/20417", both("scooter")),
    ("KF 2026 0338", both("crop")),
    ("OF/2026/5521", both("office")),
    ("What did I pay for my scooter insurance last year?", {"scooter_old"}),
    ("How much will the insurance of my bicycle cost next year?", {"cycle_new"}),
    ("insurance for my dog", both("pet")),
    ("When does the cover for my guitar end?", both("guitar")),
    ("fire safety discount", both("shop")),
    ("premium paid for the wheat field", {"crop_old"}),
    ("What is the late fee for the office policy?", both("office")),
    ("Is my trip abroad insured?", both("travel")),
    ("gold and jewellery cover", both("jewellery")),
    ("renewal notice for the solar panels", {"solar_new"}),
    ("How much did I pay to insure my camera?", {"camera_old"}),
    ("notebook computer insurance", both("laptop")),
    ("Which discount do I get for pilot training?", both("drone")),
    ("accident cover renewal price", {"accident_new"}),
    ("Who do I write to about my shop?", both("shop")),
    # Written after we improved search, to check it with questions it was not tuned for: 20 of 20 in the top 5.
    ("PA-61530",both("accident")),
    ("jw 99120",both("jewellery")),
    ("When do I have to renew my motorcycle cover?",both("scooter")),
    ("How much was the insurance of my puppy last year?",{"pet_old"}),
    ("price of the travel renewal",{"travel_new"}),
    ("What does the drone insurance cost?",both("drone")),
    ("email address of the solar insurer",both("solar")),
    ("Do I get money back if my necklace is stolen?",both("jewellery")),
    ("student discount",both("laptop")),
    ("What is covered for my office furniture?",both("office")),
    ("farm insurance",both("crop")),
    ("Which insurer covers my lens and photo gear?",both("camera")),
    ("last year's hospital insurance premium",{"health_old"}),
    ("What will I pay for the house next year?",{"home_new"}),
    ("When does the bike policy CY-3108 run out?",both("cycle")),
    ("musical instrument insurance",both("guitar")),
    ("Who do I contact about the store insurance?",both("shop")),
    ("no claim bonus",both("scooter")),
    ("GST in the premium",both("office")),
    ("Is my flat insured for 30 lakh?",both("home")),
]


def score() -> Result:
    result = Result("Search")
    vectors = embed([as_question(question) for question, _ in QUESTIONS])
    with samples_in_database() as (db, owner):
        ways = {
            "meaning only": lambda question, vector: [chunk for chunk, _ in by_meaning(db, owner, vector)],
            "words only": lambda question, vector: [chunk for chunk, _ in by_words(db, owner, question)],
            "both": lambda question, vector: search(db, owner, question, vector),
        }
        first, top5 = dict.fromkeys(ways, 0), dict.fromkeys(ways, 0)
        for (question, wanted), vector in zip(QUESTIONS, vectors, strict=True):
            for way, find in ways.items():
                found = [chunk.document.filename for chunk in find(question, vector)[:5]]
                first[way] += found[:1] != [] and found[0] in wanted
                top5[way] += bool(wanted & set(found))
            result.add(found[:1] != [] and found[0] in wanted, f"{question} First: {', '.join(found[:3]) or 'nothing'}")
    for way in ways:
        result.details.append(f"{way}: right paper first {first[way]}, in the top 5 {top5[way]}, of {len(QUESTIONS)}")
    result.rows = [
        Row("Right paper in the top 5", top5["both"], len(QUESTIONS), 90),
        Row("Right paper comes first", first["both"], len(QUESTIONS), 80),
    ]
    return result


if __name__ == "__main__":
    show(score())
