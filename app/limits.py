"""How much one person, and everybody together, may use. Every use costs us money at Sarvam.

There are two walls: a number of uses in 24 hours, and a budget in rupees that never starts again by itself.
At home there is no limit. On the public server the numbers are set in server/docker-compose.yml.
"""

from datetime import UTC, datetime, timedelta
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import config
from app.models import Use

Kind = Literal["paper", "request"]
DAY = timedelta(days=1)

# Prices in rupees, from docs.sarvam.ai on 29 December 2026.
FIELDS_OF_A_PAGE = 1.0
TEXT_OF_A_PAGE = 0.5
TRANSLATED_LETTER = 0.002
SPOKEN_LETTER = 0.003
SMALL_CALLS = 0.2  # all the calls to Sarvam 105B, Prism and the embeddings for one request, with room to spare


class LimitReached(Exception):
    pass


def use(db: Session, owner: int, kind: Kind, rupees: float = 0) -> None:
    """Count one use, or refuse it."""
    each, everybody = config.LIMITS[kind]
    if not each:
        return
    wait_for_your_turn(db)
    count = select(func.count()).select_from(Use).where(Use.kind == kind, Use.at > datetime.now(UTC) - DAY)
    if db.scalar(count.where(Use.user_id == owner)) >= each:
        db.rollback()
        raise LimitReached(f"This demo allows {each} {kind}s per person in 24 hours. Please come back tomorrow.")
    if db.scalar(count) >= everybody:
        db.rollback()
        raise LimitReached("Many people used this demo today, and its daily limit is reached. Please come back tomorrow.")
    check_budget(db, rupees)
    db.add(Use(user_id=owner, kind=kind, rupees=rupees))
    db.commit()


def pay(db: Session, owner: int, rupees: float) -> None:
    """Call this right before something expensive. Every try counts, also one that fails later."""
    if not config.BUDGET:
        return
    with Session(db.get_bind()) as own:  # its own session, so the caller keeps its row lock
        wait_for_your_turn(own)
        check_budget(own, rupees)
        own.add(Use(user_id=owner, kind="money", rupees=rupees))
        own.commit()


def wait_for_your_turn(db: Session) -> None:
    # The lock makes requests count one after the other, so 50 at the same moment cannot slip through.
    db.execute(select(func.pg_advisory_xact_lock(1)))


def check_budget(db: Session, rupees: float) -> None:
    if config.BUDGET and db.scalar(select(func.coalesce(func.sum(Use.rupees), 0))) + rupees > config.BUDGET:
        db.rollback()
        raise LimitReached("This free demo has used up its credit for now. Thank you for trying it.")
