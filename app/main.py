"""The API. Other programs, such as our future web app, talk to the project through this file.

Run: uv run --env-file .env uvicorn app.main:app --reload
Then open http://127.0.0.1:8000/docs
"""

import logging
from typing import Annotated

import httpx
from fastapi import Depends, FastAPI, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sarvamai import SarvamAI
from sarvamai.core.api_error import ApiError
from sqlalchemy.orm import Session

from app import storage
from app.answerer import answer_question
from app.chunker import split, title_of
from app.checker import fields_to_confirm, invalid_fields
from app.comparer import compare
from app.db import get_db
from app.drafter import Email, draft_email
from app.embedder import Embed, as_paper, as_question, get_embedder
from app.models import Chunk, Document, DocumentField
from app.policy import Policy
from app.reader import ReadField, read_paper, read_text
from app.sarvam import get_client
from app.search import search

app = FastAPI(title="agent-pwork")
Database = Annotated[Session, Depends(get_db)]
Sarvam = Annotated[SarvamAI, Depends(get_client)]
Embedder = Annotated[Embed, Depends(get_embedder)]


def current_user() -> int:
    """The one local user. Phase 9 replaces this with a real login."""
    return 1


Owner = Annotated[int, Depends(current_user)]

# Everything that can go wrong while we talk to Sarvam. DraftError and AnswerError are RuntimeErrors.
SARVAM_ERRORS = (ApiError, httpx.HTTPError, RuntimeError, TimeoutError)


class FieldOut(BaseModel):
    name: str
    value: str | None
    confidence: float
    page: int | None
    please_confirm: str | None  # the reason, or empty when the field is fine


class DocumentOut(BaseModel):
    id: int
    filename: str
    status: str
    fields: list[FieldOut]


class Corrections(BaseModel):
    """Send only the fields you want to confirm or correct."""

    model_config = ConfigDict(extra="forbid", coerce_numbers_to_str=True)

    insurer: str | None = None
    policy_number: str | None = None
    premium: str | None = None
    discount_percent: str | None = None
    expiry_date: str | None = None


class CompareIn(BaseModel):
    old_document_id: int
    new_document_id: int
    your_name: str | None = None


class CompareOut(BaseModel):
    changes: list[str]
    email: Email | None  # empty when nothing got worse, so no email is needed


class QuestionIn(BaseModel):
    question: str = Field(min_length=1, max_length=500)


class Source(BaseModel):
    document_id: int
    filename: str
    page: int
    text: str


class AnswerOut(BaseModel):
    answer: str
    sources: list[Source]  # empty when the answer was not found


@app.post("/documents", status_code=201)
def upload(file: UploadFile, db: Database, owner: Owner) -> DocumentOut:
    """Upload a policy or a renewal letter."""
    content = file.file.read(storage.MAX_BYTES + 1)  # never load a huge file into memory
    try:
        stored_name = storage.save_file(content)
    except storage.FileTooLarge as error:
        raise HTTPException(413, str(error)) from None
    except storage.WrongFileType as error:
        raise HTTPException(415, str(error)) from None

    document = Document(user_id=owner, filename=file.filename or "unnamed", stored_name=stored_name)
    try:
        db.add(document)
        db.commit()
    except Exception:
        storage.file_path(stored_name).unlink()  # do not keep a file that no row points to
        raise
    return show(document)


@app.get("/documents/{document_id}")
def get_document(document_id: int, db: Database, owner: Owner) -> DocumentOut:
    """See a paper and its fields."""
    return show(find(db, owner, document_id))


@app.post("/documents/{document_id}/read")
def read(document_id: int, db: Database, owner: Owner, sarvam: Sarvam, embed: Embedder) -> DocumentOut:
    """Read the five fields and all the text, and save them. A paper is paid for only once."""
    # The lock makes a second click wait, so we never pay twice for the same paper.
    # Each part is saved by itself: if the second fails, trying again does not repeat the first.
    document = find(db, owner, document_id, lock=True)
    if document.status == "uploaded":
        try:
            fields = read_paper(sarvam, storage.file_path(document.stored_name))
        except SARVAM_ERRORS as error:
            raise sarvam_failed("read the paper", error) from error
        document.fields = [
            DocumentField(
                name=field.name,
                value=None if field.value is None else str(field.value),
                confidence=field.confidence,
                page=field.page,
            )
            for field in fields
        ]
        document.status = "read"
        db.commit()

    document = find(db, owner, document_id, lock=True)
    if not document.indexed:
        try:
            document.chunks = make_chunks(document, sarvam, embed)
        except SARVAM_ERRORS as error:
            raise sarvam_failed("prepare the paper for search", error) from error
        document.indexed = True
        db.commit()
    return show(document)


@app.patch("/documents/{document_id}/fields")
def confirm_fields(document_id: int, corrections: Corrections, db: Database, owner: Owner) -> DocumentOut:
    """Confirm or correct fields that the AI was not sure about."""
    document = find(db, owner, document_id, lock=True)
    if document.status != "read":
        raise HTTPException(409, f"Read document {document_id} first")

    new_values = corrections.model_dump(exclude_none=True)
    values = {field.name: field.value for field in document.fields} | new_values
    wrong = invalid_fields([ReadField(name, value, 1, None) for name, value in values.items()])
    if bad := sorted(wrong & new_values.keys()):
        raise HTTPException(422, f"Not a valid value: {', '.join(bad)}")

    for field in document.fields:
        if field.name in new_values:
            field.value = new_values[field.name].strip()
            field.confirmed = True
    db.commit()
    return show(document)


@app.post("/compare")
def compare_documents(request: CompareIn, db: Database, owner: Owner, sarvam: Sarvam) -> CompareOut:
    """Find what changed and draft the email. Nothing is sent."""
    old = to_policy(find(db, owner, request.old_document_id))
    new = to_policy(find(db, owner, request.new_document_id))
    try:
        changes = compare(old, new)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None

    email = None
    if changes.worth_asking:
        try:
            email = draft_email(sarvam, changes, request.your_name)
        except SARVAM_ERRORS as error:
            raise sarvam_failed("write the email", error) from error
    return CompareOut(changes=changes.lines(), email=email)


@app.post("/search")
def search_papers(request: QuestionIn, db: Database, owner: Owner, embed: Embedder) -> list[Source]:
    """Find the pieces of your papers that fit the question best."""
    return [to_source(chunk) for chunk in find_chunks(db, owner, request.question, embed)]


@app.post("/ask")
def ask(request: QuestionIn, db: Database, owner: Owner, sarvam: Sarvam, embed: Embedder) -> AnswerOut:
    """Ask a question about your papers. The answer comes with the pages that prove it."""
    chunks = find_chunks(db, owner, request.question, embed)
    try:
        answer, sources = answer_question(sarvam, request.question, chunks)
    except SARVAM_ERRORS as error:
        raise sarvam_failed("answer the question", error) from error
    return AnswerOut(answer=answer, sources=[to_source(chunk) for chunk in sources])


def find_chunks(db: Session, owner: int, question: str, embed: Embed) -> list[Chunk]:
    try:
        (vector,) = embed([as_question(question)])
    except SARVAM_ERRORS as error:
        raise sarvam_failed("search your papers", error) from error
    return search(db, owner, question, vector)


def to_source(chunk: Chunk) -> Source:
    return Source(
        document_id=chunk.document_id, filename=chunk.document.filename, page=chunk.page, text=chunk.text
    )


def find(db: Session, owner: int, document_id: int, lock: bool = False) -> Document:
    # populate_existing: after waiting for the lock, load the row again. It may have changed.
    document = db.get(Document, document_id, with_for_update=lock or None, populate_existing=lock)
    if document is None or document.user_id != owner:  # do not even say that it exists
        raise HTTPException(404, f"Document {document_id} not found")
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


def reasons_to_confirm(document: Document) -> dict[str, str]:
    reasons = fields_to_confirm(
        [ReadField(field.name, field.value, field.confidence, field.page) for field in document.fields]
    )
    confirmed = {field.name for field in document.fields if field.confirmed}
    return {name: reason for name, reason in reasons.items() if name not in confirmed}


def to_policy(document: Document) -> Policy:
    """Refuse to compare facts that nobody has checked."""
    if document.status != "read":
        raise HTTPException(409, f"Read document {document.id} first")
    if reasons := reasons_to_confirm(document):
        raise HTTPException(409, f"Confirm these fields of document {document.id} first: {', '.join(reasons)}")
    return Policy(**{field.name: field.value for field in document.fields})


def show(document: Document) -> DocumentOut:
    reasons = reasons_to_confirm(document)
    return DocumentOut(
        id=document.id,
        filename=document.filename,
        status=document.status,
        fields=[
            FieldOut(
                name=field.name,
                value=field.value,
                confidence=field.confidence,
                page=field.page,
                please_confirm=reasons.get(field.name),
            )
            for field in document.fields
        ],
    )


def sarvam_failed(task: str, error: Exception) -> HTTPException:
    """Full details go to our log. The user gets a short message."""
    logging.getLogger("uvicorn.error").error("Sarvam could not %s: %r", task, error)
    return HTTPException(502, f"Could not {task}. Please try again.")
