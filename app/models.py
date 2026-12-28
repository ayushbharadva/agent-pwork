"""The database tables, written as Python classes."""

from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import CheckConstraint, Computed, ForeignKey, Index, MetaData, UniqueConstraint, func, literal_column
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import DateTime

from app.embedder import SIZE
from app.safety import UNSAFE_LIMIT


def clean_text(text):
    """Prepare text for word search, inside PostgreSQL. Papers and questions get the same treatment.

    9,200 becomes 9200, and MH-4471 becomes "MH 4471", so "4471" and "mh 4471" find it too.
    """
    without_commas = func.regexp_replace(text, r"(\d),(?=\d)", r"\1", "g")
    return func.regexp_replace(without_commas, "[-/]", " ", "g")


class Base(DeclarativeBase):
    # Fixed names for rules and links, so Alembic can find them later.
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_name)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


class User(Base):
    """An account, and the owner of papers."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str | None] = mapped_column(unique=True)  # always in small letters. Empty: a guest
    password_hash: Mapped[str]  # empty for a guest, and no password fits an empty one
    wrong_tries: Mapped[int] = mapped_column(default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Login(Base):
    """One browser that is signed in."""

    __tablename__ = "logins"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Document(Base):
    """One uploaded paper."""

    __tablename__ = "documents"
    __table_args__ = (CheckConstraint("status IN ('uploaded', 'read')", name="status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str]  # the name you gave it, only for showing
    stored_name: Mapped[str] = mapped_column(unique=True)  # the safe name on our disk
    sample: Mapped[bool] = mapped_column(default=False, server_default="false")  # one of our made-up papers
    status: Mapped[str] = mapped_column(default="uploaded")
    indexed: Mapped[bool] = mapped_column(default=False)  # True when its text can be searched
    unsafe_score: Mapped[float | None]  # 0 to 1: does its text give orders to an AI? Empty until checked
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    fields: Mapped[list["DocumentField"]] = relationship(
        order_by="DocumentField.id", cascade="all, delete-orphan"
    )
    chunks: Mapped[list["Chunk"]] = relationship(
        order_by="Chunk.id", cascade="all, delete-orphan", back_populates="document"
    )

    @hybrid_property
    def safe(self) -> bool:
        """Also works inside a search. A paper that was never checked is not safe."""
        return self.unsafe_score is not None and self.unsafe_score < UNSAFE_LIMIT

    @safe.inplace.expression
    @classmethod
    def _safe(cls):
        return func.coalesce(cls.unsafe_score < UNSAFE_LIMIT, False)


class Task(Base):
    """One job for the agent: "handle this renewal letter". Its progress is saved by LangGraph, under this id."""

    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    your_name: Mapped[str | None]  # for the end of the email
    error: Mapped[str | None]  # why the last job stopped. Empty when all is well
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    document: Mapped[Document] = relationship()


class Approval(Base):
    """Your decision about one exact email. It keeps the text, so we can always see what you approved."""

    __tablename__ = "approvals"
    __table_args__ = (
        UniqueConstraint("task_id", "draft_version"),  # one decision per text, even if a step runs twice
        CheckConstraint("decision IN ('approved', 'rejected')", name="decision"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"))
    draft_version: Mapped[int]
    recipient: Mapped[str]
    subject: Mapped[str]
    body: Mapped[str]
    decision: Mapped[str]
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Action(Base):
    """Something we did in the outside world. The row is saved before we do it, so a second try can find it."""

    __tablename__ = "actions"
    __table_args__ = (UniqueConstraint("approval_id", "tool"),)  # one approval allows one email

    id: Mapped[int] = mapped_column(primary_key=True)
    approval_id: Mapped[int] = mapped_column(ForeignKey("approvals.id", ondelete="CASCADE"))
    tool: Mapped[str]
    unique_key: Mapped[str] = mapped_column(unique=True)  # goes into the email as its id
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # empty: started, but did it work?

    approval: Mapped[Approval] = relationship()


class FollowUp(Base):
    """When to look for a reply to one sent email."""

    __tablename__ = "follow_ups"

    id: Mapped[int] = mapped_column(primary_key=True)
    approval_id: Mapped[int] = mapped_column(ForeignKey("approvals.id", ondelete="CASCADE"), unique=True)
    run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    done: Mapped[bool] = mapped_column(default=False)


class Use(Base):
    """One thing that cost us money. It counts what a person used today, and what we spent in total."""

    __tablename__ = "uses"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str]  # "paper", "request", "sample", or "money" for only a price
    connection: Mapped[str | None]  # the internet address. We forget it after 24 hours
    rupees: Mapped[float] = mapped_column(default=0, server_default="0")  # never less than the real price
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class Spoken(Base):
    """The result of a task in one language, as text and as a voice. Saved, so we pay for each only once."""

    __tablename__ = "spoken"
    __table_args__ = (UniqueConstraint("task_id", "language", "english"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"))
    language: Mapped[str]  # such as "hi-IN"
    english: Mapped[str]  # what we translated. When the result changes, this changes, and we translate again
    text: Mapped[str]
    audio: Mapped[bytes | None]  # an mp3. Empty until somebody listens


class DocumentField(Base):
    """One fact read from a paper, such as the premium."""

    __tablename__ = "document_fields"
    __table_args__ = (UniqueConstraint("document_id", "name"),)  # a paper has only one premium

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    name: Mapped[str]
    value: Mapped[str | None]  # empty means "not found in the paper"
    confidence: Mapped[float]
    page: Mapped[int | None]
    confirmed: Mapped[bool] = mapped_column(default=False)  # True after you checked it


class Chunk(Base):
    """A small piece of a paper's text, with its numbers for search."""

    __tablename__ = "chunks"
    __table_args__ = (Index("ix_chunks_words", "words", postgresql_using="gin"),)  # makes word search fast

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    page: Mapped[int]
    text: Mapped[str]
    embedding: Mapped[list[float]] = mapped_column(Vector(SIZE))
    # PostgreSQL fills this by itself: the important words of the text.
    words: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed(func.to_tsvector(literal_column("'english'::regconfig"), clean_text(literal_column("text"))), persisted=True)
    )

    document: Mapped[Document] = relationship(back_populates="chunks")
