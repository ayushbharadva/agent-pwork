"""Find the right pieces of your papers."""

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import Chunk


def by_meaning(db: Session, owner: int, question_vector: list[float], limit: int = 5) -> list[Chunk]:
    """The chunks whose numbers are closest to the question, from this owner only."""
    distance = Chunk.embedding.cosine_distance(question_vector)
    query = (
        select(Chunk)
        .where(Chunk.user_id == owner)
        .order_by(distance, Chunk.id)
        .limit(limit)
        .options(joinedload(Chunk.document))
    )
    return list(db.scalars(query))
