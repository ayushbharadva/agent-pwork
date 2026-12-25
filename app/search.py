"""Find the right pieces of your papers.

By meaning:  "car insurance" finds "motor policy". Weak with codes such as MH-4471.
By words:    finds MH-4471 exactly. Does not know that car and motor are the same.
Both lists together find more than each one alone.
"""

from sqlalchemy import Text, func, literal_column, select
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.orm import Session, contains_eager

from app.models import Chunk, Document, clean_text

CANDIDATES = 20  # how many each search may suggest
Ranked = list[tuple[Chunk, int]]  # a chunk and its place: 1 is best


def search(db: Session, owner: int, question: str, question_vector: list[float], limit: int = 5) -> list[Chunk]:
    return merge(by_meaning(db, owner, question_vector), by_words(db, owner, question))[:limit]


def by_meaning(db: Session, owner: int, question_vector: list[float]) -> Ranked:
    """The chunks whose numbers are closest to the question, from this owner only."""
    score = 1 - Chunk.embedding.cosine_distance(question_vector)
    return ranked(db, select(Chunk, score.label("score")).where(Chunk.user_id == owner))


def by_words(db: Session, owner: int, question: str) -> Ranked:
    """The chunks that share the most words with the question, from this owner only."""
    # PostgreSQL joins the words with "and". We want "or": one shared word is enough.
    all_words = func.plainto_tsquery("english", clean_text(question))
    any_word = func.replace(all_words.cast(Text), " & ", " | ").cast(TSQUERY)
    score = func.ts_rank(Chunk.words, any_word)
    query = select(Chunk, score.label("score")).where(Chunk.user_id == owner, Chunk.words.op("@@")(any_word))
    return ranked(db, query)


def ranked(db: Session, query) -> Ranked:
    """Best first. Chunks with the same score share the same place."""
    query = query.join(Chunk.document).where(Document.safe)  # blocked papers are never found
    query = query.order_by(literal_column("score").desc(), Chunk.id).limit(CANDIDATES)
    rows = db.execute(query.options(contains_eager(Chunk.document))).all()
    scores = [score for _, score in rows]
    return [(chunk, 1 + scores.index(score)) for chunk, score in rows]


def merge(*lists: Ranked) -> list[Chunk]:
    """Reciprocal rank fusion: a chunk gets 1 / (60 + place) points from each list."""
    points: dict[Chunk, float] = {}
    for places in lists:
        for chunk, place in places:
            points[chunk] = points.get(chunk, 0) + 1 / (60 + place)
    return sorted(points, key=lambda chunk: (-points[chunk], chunk.id))
