"""How much one person, and everybody together, may use. Every use costs us money at Sarvam.

There are two walls: a number of uses in 24 hours, and a budget in rupees. The total budget never starts again by itself.
The made-up sample papers have their own numbers, and a part of the budget is kept for them. So they still work when
somebody used up the rest. At home there is no limit. The numbers of the public server: server/docker-compose.yml.
"""

from datetime import UTC, datetime, timedelta
from ipaddress import ip_address, ip_network
from typing import Literal

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app import config
from app.models import Use

Kind = Literal["paper", "request", "sample", "money"]
DAY = timedelta(days=1)

# Prices in rupees, from docs.sarvam.ai on 29 December 2026.
FIELDS_OF_A_PAGE = 1.0
TEXT_OF_A_PAGE = 0.5
TRANSLATED_LETTER = 0.002
SPOKEN_LETTER = 0.003
SMALL_CALLS = 0.2  # all the calls to Sarvam 105B, Prism and the embeddings for one request, with room to spare
SMALL_CALLS_FOR_A_SAMPLE = 0.05  # only the email: the paper is already read and checked

FOR_YOUR_OWN_PAPERS = 0.8  # this part of the budget. The rest is kept for the sample papers


class LimitReached(Exception):
    pass


def use(db: Session, owner: int, kind: Kind, rupees: float = 0, connection: str | None = None) -> None:
    """Count one use, or refuse it."""
    each, one_connection, everybody = config.LIMITS[kind]
    if not each:
        return
    wait_for_your_turn(db)
    now = datetime.now(UTC)
    db.execute(update(Use).where(Use.at < now - DAY, Use.connection.is_not(None)).values(connection=None))
    count = select(func.count()).select_from(Use).where(Use.kind == kind, Use.at > now - DAY)
    name = "step" if kind == "sample" else kind
    if db.scalar(count.where(Use.user_id == owner)) >= each:
        refuse(db, kind, f"This demo allows {each} {name}s per person in 24 hours.")
    if connection and db.scalar(count.where(Use.connection == connection)) >= one_connection:
        refuse(db, kind, "Your internet connection used this demo very often today.")
    if db.scalar(count) >= everybody:
        refuse(db, kind, "Many people used this demo today, and its daily limit is reached.")
    # A new paper costs nothing yet, but do not take it when there is no money to read it.
    check_budget(db, kind, FIELDS_OF_A_PAGE + TEXT_OF_A_PAGE if kind == "paper" else rupees)
    db.add(Use(user_id=owner, kind=kind, rupees=rupees, connection=connection))
    db.commit()


def pay(db: Session, owner: int, rupees: float) -> None:
    """Call this right before something expensive. Every try counts, also one that fails later."""
    if not config.BUDGET:
        return
    with Session(db.get_bind()) as own:  # its own session, so the caller keeps its row lock
        wait_for_your_turn(own)
        check_budget(own, "money", rupees)
        own.add(Use(user_id=owner, kind="money", rupees=rupees))
        own.commit()


def wait_for_your_turn(db: Session) -> None:
    # The lock makes requests count one after the other, so 50 at the same moment cannot slip through.
    db.execute(select(func.pg_advisory_xact_lock(1)))


def check_budget(db: Session, kind: Kind, rupees: float) -> None:
    if not rupees:  # what is free always works
        return
    part = 1 if kind == "sample" else FOR_YOUR_OWN_PAPERS
    spent = select(func.coalesce(func.sum(Use.rupees), 0))
    today = spent.where(Use.at > datetime.now(UTC) - DAY)
    for budget, query in ((config.BUDGET_A_DAY, today), (config.BUDGET, spent)):
        if budget and db.scalar(query) + rupees > budget * part:
            refuse(db, kind, "This free demo has used up its credit for now.")


def refuse(db: Session, kind: Kind, reason: str) -> None:
    db.rollback()
    what_now = "Please come back tomorrow." if kind == "sample" else "You can still try the made-up papers."
    raise LimitReached(f"{reason} {what_now}")


def connection_of(address: str | None) -> str | None:
    """One home. With the new long addresses (IPv6), one home has billions of them, but all start the same."""
    try:
        ip = ip_address(address or "")
    except ValueError:
        return None
    return str(ip if ip.version == 4 else ip_network((ip, 64), strict=False))
