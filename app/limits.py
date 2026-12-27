"""How much one person, and everybody together, may use in 24 hours. Every use costs us money at Sarvam.

At home there is no limit. On the public server the numbers are set in docker-compose.server.yml.
"""

from datetime import UTC, datetime, timedelta
from typing import Literal

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app import config
from app.models import Use

Kind = Literal["paper", "request"]
DAY = timedelta(days=1)


class LimitReached(Exception):
    pass


def use(db: Session, owner: int, kind: Kind) -> None:
    """Count one use, or refuse it."""
    each, everybody = config.LIMITS[kind]
    if not each:
        return
    # The lock makes requests count one after the other, so 50 at the same moment cannot slip through.
    db.execute(select(func.pg_advisory_xact_lock(1)))
    db.execute(delete(Use).where(Use.at < datetime.now(UTC) - DAY))
    count = select(func.count()).select_from(Use).where(Use.kind == kind)
    if db.scalar(count.where(Use.user_id == owner)) >= each:
        db.rollback()
        raise LimitReached(f"This demo allows {each} {kind}s per person in 24 hours. Please come back tomorrow.")
    if db.scalar(count) >= everybody:
        db.rollback()
        raise LimitReached("Many people used this demo today, and its daily limit is reached. Please come back tomorrow.")
    db.add(Use(user_id=owner, kind=kind))
    db.commit()
