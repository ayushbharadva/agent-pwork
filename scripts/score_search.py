"""Ask 12 questions about the samples and check if the right paper comes first.

The text of the samples is read with Sarvam once (about Rs. 6) and kept in samples/pages.json.
Nothing stays in the database.
Run: uv run --env-file .env python -m scripts.score_search
"""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

from app.chunker import Page, split, title_of
from app.db import SessionLocal
from app.embedder import as_paper, as_question, embed
from app.models import Chunk, Document, User
from app.reader import read_text
from app.sarvam import get_client
from app.search import by_meaning, by_words, search

SAMPLES = Path("samples")
PAGES = SAMPLES / "pages.json"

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


def load_pages() -> dict[str, list[Page]]:
    if not PAGES.exists():
        client = get_client()
        files = sorted(SAMPLES.glob("*.pdf"))
        with ThreadPoolExecutor(max_workers=6) as pool:
            texts = pool.map(lambda file: read_text(client, file), files)
        saved = {file.stem: [asdict(page) for page in pages] for file, pages in zip(files, texts, strict=True)}
        PAGES.write_text(json.dumps(saved, indent=2, ensure_ascii=False) + "\n")
    return {name: [Page(**page) for page in pages] for name, pages in json.loads(PAGES.read_text()).items()}


def main() -> None:
    papers = load_pages()
    pieces = [(name, title_of(pages), piece) for name, pages in papers.items() for piece in split(pages)]
    vectors = embed([as_paper(title, piece.text) for _, title, piece in pieces])
    question_vectors = embed([as_question(question) for question, _ in QUESTIONS])

    with SessionLocal() as db:  # never committed, so everything disappears at the end
        owner = User(email="score-search@localhost")
        db.add(owner)
        db.flush()
        documents = {name: Document(user_id=owner.id, filename=name, stored_name=f"score-{name}") for name in papers}
        db.add_all(documents.values())
        for (name, _, piece), vector in zip(pieces, vectors, strict=True):
            documents[name].chunks.append(
                Chunk(user_id=owner.id, page=piece.page, text=piece.text, embedding=vector)
            )
        db.flush()

        ways = {
            "meaning": lambda question, vector: [chunk for chunk, _ in by_meaning(db, owner.id, vector)],
            "words": lambda question, vector: [chunk for chunk, _ in by_words(db, owner.id, question)],
            "both": lambda question, vector: search(db, owner.id, question, vector),
        }
        right = dict.fromkeys(ways, 0)
        for (question, wanted), vector in zip(QUESTIONS, question_vectors, strict=True):
            print(question)
            for way, find in ways.items():
                found = [chunk.document.filename for chunk in find(question, vector)]
                good = bool(found) and found[0] in wanted
                right[way] += good
                print(f"    {'ok   ' if good else 'WRONG'} {way:8} {', '.join(found[:3]) or 'nothing'}")
        db.rollback()

    print()
    for way, count in right.items():
        print(f"Right paper first, {way}: {count} of {len(QUESTIONS)}")


if __name__ == "__main__":
    main()
