"""Find the right pieces of your papers.

By meaning:  "car insurance" finds "motor policy". Weak with codes such as MH-4471.
By words:    finds MH-4471 exactly. Does not know that car and motor are the same.
Both lists together find more than each one alone.
"""

from math import log

from sqlalchemy import case, func, literal_column, select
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
    """The chunks that have at least half of the question's words, from this owner only.

    A rare word counts more. Almost every paper says "premium", so that word tells us little. "Guitar" is in two
    papers, so it tells us a lot. Without this, "Who do I write to about my car?" found every paper with "Write to".
    """
    mine = select(func.count()).select_from(Chunk).where(Chunk.user_id == owner)
    total = db.scalar(mine)
    words = db.scalars(select(func.unnest(func.tsvector_to_array(func.to_tsvector("english", clean_text(question))))))
    found, everything = [], 0.0
    for word in words.all():
        has_word = Chunk.words.op("@@")(func.quote_literal(word).cast(TSQUERY))
        rare = log(1 + total / max(1, db.scalar(mine.where(has_word))))
        found.append(case((has_word, rare), else_=0.0))
        everything += rare
    if not everything:  # no papers, or only words like "the"
        return []
    score = sum(found) / everything
    return ranked(db, select(Chunk, score.label("score")).where(Chunk.user_id == owner, score >= 0.5))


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
