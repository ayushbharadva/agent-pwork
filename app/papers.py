"""Everything we do with one saved paper. The API and the agent both use this file."""

import re

from sarvamai import SarvamAI
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import limits, samples, storage
from app.checker import fields_to_confirm, invalid_fields
from app.chunker import split, title_of
from app.embedder import Embed, as_paper
from app.models import Chunk, Document, DocumentField
from app.pages import count_pages
from app.policy import Policy
from app.reader import ReadField, read_paper, read_text
from app.safety import unsafe_score

EMAIL_ADDRESS = r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"


class PaperNotFound(Exception):
    pass


class NotReady(Exception):
    """The paper must be read or confirmed first."""


def find(db: Session, owner: int, document_id: int, lock: bool = False) -> Document:
    # populate_existing: after waiting for the lock, load the row again. It may have changed.
    document = db.get(Document, document_id, with_for_update=lock or None, populate_existing=lock)
    if document is None or document.user_id != owner:  # do not even say that it exists
        raise PaperNotFound(f"Document {document_id} not found")
    return document


def read(db: Session, owner: int, document_id: int, sarvam: SarvamAI, embed: Embed) -> Document:
    """Read the five fields and all the text, and save them. A paper is paid for only once."""
    # The lock makes a second click wait, so we never pay twice for the same paper.
    # Each part is saved by itself: if the second fails, trying again does not repeat the first.
    document = find(db, owner, document_id, lock=True)
    if document.status == "uploaded" and document.sample:
        samples.fill(document, storage.file_path(document.stored_name).read_bytes())
    if document.status == "uploaded":
        pay_for_pages(db, document, limits.FIELDS_OF_A_PAGE)
        document.fields = [
            DocumentField(
                name=field.name,
                value=None if field.value is None else str(field.value),
                confidence=field.confidence,
                page=field.page,
            )
            for field in read_paper(sarvam, storage.file_path(document.stored_name))
        ]
        document.status = "read"
        db.commit()

    document = find(db, owner, document_id, lock=True)
    if not document.indexed:
        pay_for_pages(db, document, limits.TEXT_OF_A_PAGE)
        document.chunks = make_chunks(document, sarvam, embed)
        document.indexed = True
    db.commit()  # also gives the lock back when there was nothing to do
    return document


def pay_for_pages(db: Session, document: Document, rupees: float) -> None:
    limits.pay(db, document.user_id, rupees * count_pages(storage.file_path(document.stored_name)))


def check(db: Session, owner: int, document_id: int, sarvam: SarvamAI) -> Document:
    """Look for hidden orders in the text, once per paper. Until then, nothing may use the paper."""
    document = find(db, owner, document_id, lock=True)
    if document.unsafe_score is None:
        pages: dict[int, str] = {}
        for chunk in document.chunks:
            pages[chunk.page] = pages.get(chunk.page, "") + chunk.text + "\n"
        document.unsafe_score = unsafe_score(sarvam, list(pages.values()))
    db.commit()
    return document


def make_chunks(document: Document, sarvam: SarvamAI, embed: Embed) -> list[Chunk]:
    """Read the text, cut it into pieces, and turn each piece into numbers."""
    pages = read_text(sarvam, storage.file_path(document.stored_name))
    pieces, title = split(pages), title_of(pages)
    vectors = embed([as_paper(title, piece.text) for piece in pieces])
    return [
        Chunk(user_id=document.user_id, page=piece.page, text=piece.text, embedding=vector)
        for piece, vector in zip(pieces, vectors, strict=True)
    ]


def confirm(db: Session, owner: int, document_id: int, new_values: dict[str, str]) -> Document:
    """Save the values that you confirmed or corrected."""
    document = find(db, owner, document_id, lock=True)
    if document.status != "read":
        raise NotReady(f"Read document {document_id} first")
    refuse_wrong_values(document, new_values)
    for field in document.fields:
        if field.name in new_values:
            field.value = new_values[field.name].strip()
            field.confirmed = True
    db.commit()
    return document


def refuse_wrong_values(document: Document, new_values: dict[str, str]) -> None:
    values = {field.name: field.value for field in document.fields} | new_values
    wrong = invalid_fields([ReadField(name, value, 1, None) for name, value in values.items()])
    if bad := sorted(wrong & new_values.keys()):
        raise ValueError(f"Not a valid value: {', '.join(bad)}")


def reasons_to_confirm(document: Document) -> dict[str, str]:
    reasons = fields_to_confirm(
        [ReadField(field.name, field.value, field.confidence, field.page) for field in document.fields]
    )
    confirmed = {field.name for field in document.fields if field.confirmed}
    return {name: reason for name, reason in reasons.items() if name not in confirmed}


def email_address(document: Document) -> str:
    """The address in the letter. When there is none, or more than one, you must fill it in: we do not guess."""
    found = {address.lower() for chunk in document.chunks for address in re.findall(EMAIL_ADDRESS, chunk.text)}
    return found.pop() if len(found) == 1 else ""


def to_policy(document: Document) -> Policy:
    """Refuse to compare facts that nobody has checked."""
    if document.status != "read":
        raise NotReady(f"Read document {document.id} first")
    if not document.safe:
        raise NotReady(f"Document {document.id} is blocked: its text may give orders to an AI")
    if reasons := reasons_to_confirm(document):
        raise NotReady(f"Confirm these fields of document {document.id} first: {', '.join(reasons)}")
    return Policy(**{field.name: field.value for field in document.fields})


def same_policy(db: Session, document: Document) -> list[Document]:
    """Your other safe papers with the same policy number."""
    number = next((field.value for field in document.fields if field.name == "policy_number"), None)
    query = (
        select(Document)
        .join(Document.fields)
        .where(
            Document.user_id == document.user_id,
            Document.id != document.id,
            Document.safe,
            DocumentField.name == "policy_number",
            DocumentField.value == number,
        )
        .order_by(Document.id)
    )
    return list(db.scalars(query))
