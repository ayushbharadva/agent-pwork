"""The API. Other programs, such as our future web app, talk to the project through this file.

Run: uv run --env-file .env uvicorn app.main:app --reload
Then open http://127.0.0.1:8000/docs
"""

import logging
import re
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

import httpx
from fastapi import Cookie, Depends, FastAPI, Header, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from kombu.exceptions import OperationalError
from langgraph.graph.state import CompiledStateGraph
from pydantic import BaseModel, ConfigDict, Field
from sarvamai import SarvamAI
from sarvamai.core.api_error import ApiError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import accounts, agent, config, jobs, limits, pages, papers, samples, speaker, storage
from app.answerer import answer_question
from app.comparer import compare, percent, rupees
from app.db import get_db, get_sessions
from app.drafter import Email, draft_email
from app.embedder import Embed, as_question, get_embedder
from app.mailbox import Reply
from app.models import Chunk, Document, Spoken, Task, User
from app.sarvam import get_client
from app.search import search


@asynccontextmanager
async def start(app: FastAPI) -> AsyncIterator[None]:
    """Runs once when the server starts, and closes the connection when it stops."""
    with agent.open_saver(config.DATABASE_URL) as saver:
        app.state.graph = agent.build(saver)
        yield


app = FastAPI(title="agent-pwork", lifespan=start)
Database = Annotated[Session, Depends(get_db)]
Sarvam = Annotated[SarvamAI, Depends(get_client)]
Embedder = Annotated[Embed, Depends(get_embedder)]


def signed_in(db: Database, login: Annotated[str | None, Cookie()] = None) -> User:
    """Who is asking? The browser sends the cookie with every request."""
    user = accounts.who_is(db, login) if login else None
    if user is None:
        raise HTTPException(401, "Please sign in.")
    return user


Me = Annotated[User, Depends(signed_in)]


def current_user(user: Me) -> int:
    return user.id


# Every function with an Owner works only for somebody who is signed in, and only with their papers.
Owner = Annotated[int, Depends(current_user)]


def visitor_connection(x_visitor: Annotated[str | None, Header()] = None) -> str | None:
    """The internet address of the visitor. Caddy, our front door, writes it, so nobody can invent one."""
    return limits.connection_of(x_visitor)


Connection = Annotated[str | None, Depends(visitor_connection)]


def current_spender(db: Database, owner: Owner, connection: Connection) -> int:
    limits.use(db, owner, "request", limits.SMALL_CALLS, connection)
    return owner


# The same, for functions that use AI. They cost money, so each call is counted.
Spender = Annotated[int, Depends(current_spender)]


def task_spender(task_id: int, db: Database, owner: Owner, connection: Connection) -> int:
    count_step(db, owner, find_task(db, owner, task_id).document, connection)
    return owner


# The same, for the next step of a task. A task with a sample paper has its own limit.
TaskSpender = Annotated[int, Depends(task_spender)]


def count_step(db: Session, owner: int, paper: Document, connection: str | None) -> None:
    if paper.sample:
        limits.use(db, owner, "sample", limits.SMALL_CALLS_FOR_A_SAMPLE, connection)
    else:
        limits.use(db, owner, "request", limits.SMALL_CALLS, connection)


def get_graph(request: Request) -> CompiledStateGraph:
    return request.app.state.graph


def get_queue() -> Callable[[int], object]:
    return jobs.run_task.delay


Graph = Annotated[CompiledStateGraph, Depends(get_graph)]
Queue = Annotated[Callable[[int], object], Depends(get_queue)]
Sessions = Annotated[Callable[[], Session], Depends(get_sessions)]

# Everything that can go wrong while we talk to Sarvam. DraftError and AnswerError are RuntimeErrors.
SARVAM_ERRORS = (ApiError, httpx.HTTPError, RuntimeError, TimeoutError)


class SignUpIn(BaseModel):
    email: str = Field(pattern=f"^{papers.EMAIL_ADDRESS}$", max_length=254)
    password: str = Field(min_length=10, max_length=128)


class SignInIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


class MeOut(BaseModel):
    email: str | None  # empty for a guest


class TaskIn(BaseModel):
    document_id: int  # the renewal letter
    your_name: str | None = None


class AnswerIn(BaseModel):
    question_id: str
    answer: str = Field(max_length=500)


class DecisionIn(BaseModel):
    draft_version: int  # the version you looked at
    decision: Literal["approved", "rejected"]


class DraftOut(Email):
    to: str  # empty when the letter has no clear address


class NewDraftIn(Email):
    to: str = Field(pattern=f"^{papers.EMAIL_ADDRESS}$", max_length=254)  # one address
    draft_version: int  # the version you changed


class QuestionOut(BaseModel):
    id: str
    text: str
    options: list[str]  # empty means: type the answer
    document_id: int | None = None  # the paper with the field to check
    field: str | None = None


class Proof(BaseModel):
    """Where a value was read."""

    document_id: int
    filename: str
    page: int | None
    value: str


class ChangeOut(BaseModel):
    field: str
    text: str
    old: Proof
    new: Proof


class TaskOut(BaseModel):
    id: int
    filename: str
    insurer: str | None  # empty until the letter is read
    policy_number: str | None
    status: str
    step: str | None  # the step that runs now
    error: str | None  # why it stopped. Try again with /continue
    note: str | None  # why it ended
    new_document_id: int
    old_document_id: int | None
    changes: list[ChangeOut]
    question: QuestionOut | None  # answer it with POST /tasks/{id}/answer
    draft: DraftOut | None
    draft_version: int | None
    sent_at: datetime | None  # the newest email that went out
    follow_up_at: datetime | None  # when the agent looks for a reply
    reply: Reply | None


class SpokenOut(BaseModel):
    language: str
    text: str


class TaskRow(BaseModel):
    id: int
    filename: str
    insurer: str | None  # empty until the letter is read
    policy_number: str | None
    status: str
    old_premium: str | None  # both are empty when the premium did not change
    new_premium: str | None
    created_at: datetime


@app.exception_handler(papers.PaperNotFound)
def not_found(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, 404)


@app.exception_handler(agent.WrongAnswer)
def wrong_answer(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, 422)


@app.exception_handler(papers.NotReady)
@app.exception_handler(agent.NotWaiting)
def not_ready(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, 409)


@app.exception_handler(limits.LimitReached)
def limit_reached(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, 429)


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
    pages: int
    safe: bool | None  # false: its text may give orders to an AI, so nothing uses it. Empty: not checked yet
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


@app.get("/health")
def health(db: Database) -> dict[str, bool]:
    """For Docker: are the API and its database alive?"""
    db.execute(select(1))
    return {"ok": True}


@app.post("/register", status_code=201)
def register(
    new: SignUpIn, response: Response, db: Database, login: Annotated[str | None, Cookie()] = None
) -> MeOut:
    """Make an account. You are signed in at once. A guest keeps the letters they already tried."""
    user = accounts.who_is(db, login) if login else None
    guest = user if user and user.email is None else None
    try:
        user = accounts.sign_up(db, new.email, new.password, guest)
    except accounts.EmailTaken as error:
        raise HTTPException(409, str(error)) from None
    return give_cookie(response, db, user)


@app.post("/guest", status_code=201)
def be_guest(response: Response, db: Database, connection: Connection) -> MeOut:
    """Try the sample papers without an account."""
    guest = accounts.new_guest(db)
    limits.use(db, guest.id, "sample", connection=connection)  # if this refuses, the guest is not saved
    db.commit()
    return give_cookie(response, db, guest)


@app.post("/login")
def sign_in(who: SignInIn, response: Response, db: Database) -> MeOut:
    try:
        user = accounts.sign_in(db, who.email, who.password)
    except accounts.WrongLogin as error:
        raise HTTPException(401, str(error)) from None
    except accounts.TooManyTries as error:
        raise HTTPException(429, str(error)) from None
    return give_cookie(response, db, user)


@app.post("/logout")
def sign_out(response: Response, db: Database, login: Annotated[str | None, Cookie()] = None) -> dict[str, bool]:
    """The token stops working at once, also if somebody copied it."""
    if login:
        accounts.end_login(db, login)
    response.delete_cookie("login")
    return {"signed_out": True}


@app.get("/me")
def me(user: Me) -> MeOut:
    return MeOut(email=user.email)


@app.post("/documents", status_code=201)
def upload(file: UploadFile, db: Database, owner: Owner, connection: Connection) -> DocumentOut:
    """Upload a policy or a renewal letter."""
    content = file.file.read(storage.MAX_BYTES + 1)  # never load a huge file into memory
    made_up = samples.is_sample(content)
    if not made_up and db.get(User, owner).email is None:  # a guest has no way back to a private paper, so we do not take one
        raise HTTPException(403, "Please create a free account to use your own papers.")
    try:
        stored_name = storage.save_file(content)
    except storage.FileTooLarge as error:
        raise HTTPException(413, str(error)) from None
    except storage.WrongFileType as error:
        raise HTTPException(415, str(error)) from None

    sample = config.FREE_SAMPLES and made_up
    document = Document(user_id=owner, filename=file.filename or "unnamed", stored_name=stored_name, sample=sample)
    try:
        if config.MAX_PAGES:
            count = pages.count_pages(storage.file_path(stored_name))
            if not count:  # we do not know how long it is, so we do not know what it costs
                raise HTTPException(415, "We cannot open this paper. Please try another file.")
            if count > config.MAX_PAGES:
                raise HTTPException(413, f"This demo reads papers with up to {config.MAX_PAGES} pages.")
        limits.use(db, owner, "sample" if sample else "paper", connection=connection)
        db.add(document)
        db.commit()
    except Exception:
        storage.delete_file(stored_name)  # do not keep a file that no row points to
        raise
    return show(document)


@app.get("/documents/{document_id}")
def get_document(document_id: int, db: Database, owner: Owner) -> DocumentOut:
    """See a paper and its fields."""
    return show(papers.find(db, owner, document_id))


@app.get("/documents/{document_id}/pages/{number}")
def get_page(document_id: int, number: int, db: Database, owner: Owner) -> Response:
    """One page of a paper, as a picture."""
    document = papers.find(db, owner, document_id)
    try:
        content, media_type = pages.picture(storage.file_path(document.stored_name), number)
    except pages.NoSuchPage as error:
        raise HTTPException(404, str(error)) from None
    # nosniff: the browser must treat it as a picture and nothing else. private: only your browser may keep it.
    # Vary: after somebody else signs in, the browser must ask us again and not show the kept picture.
    headers = {"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600", "Vary": "Cookie"}
    return Response(content, media_type=media_type, headers=headers)


@app.post("/documents/{document_id}/read")
def read(document_id: int, db: Database, owner: Spender, sarvam: Sarvam, embed: Embedder) -> DocumentOut:
    """Read the five fields and all the text, check that the text is safe, and save it all. A paper is paid for only once."""
    try:
        papers.read(db, owner, document_id, sarvam, embed)
        return show(papers.check(db, owner, document_id, sarvam))
    except SARVAM_ERRORS as error:
        raise sarvam_failed("read the paper", error) from error


@app.patch("/documents/{document_id}/fields")
def confirm_fields(document_id: int, corrections: Corrections, db: Database, owner: Owner) -> DocumentOut:
    """Confirm or correct fields that the AI was not sure about."""
    try:
        return show(papers.confirm(db, owner, document_id, corrections.model_dump(exclude_none=True)))
    except ValueError as error:
        raise HTTPException(422, str(error)) from None


@app.post("/compare")
def compare_documents(request: CompareIn, db: Database, owner: Spender, sarvam: Sarvam) -> CompareOut:
    """Find what changed and draft the email. Nothing is sent."""
    old = papers.to_policy(papers.find(db, owner, request.old_document_id))
    new = papers.to_policy(papers.find(db, owner, request.new_document_id))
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
def search_papers(request: QuestionIn, db: Database, owner: Spender, embed: Embedder) -> list[Source]:
    """Find the pieces of your papers that fit the question best."""
    return [to_source(chunk) for chunk in find_chunks(db, owner, request.question, embed)]


@app.post("/ask")
def ask(request: QuestionIn, db: Database, owner: Spender, sarvam: Sarvam, embed: Embedder) -> AnswerOut:
    """Ask a question about your papers. The answer comes with the pages that prove it."""
    chunks = find_chunks(db, owner, request.question, embed)
    try:
        answer, sources = answer_question(sarvam, request.question, chunks)
    except SARVAM_ERRORS as error:
        raise sarvam_failed("answer the question", error) from error
    return AnswerOut(answer=answer, sources=[to_source(chunk) for chunk in sources])


@app.post("/tasks", status_code=201)
def start_task(
    request: TaskIn, db: Database, owner: Owner, connection: Connection, graph: Graph, queue: Queue
) -> TaskOut:
    """Let the agent handle a renewal letter. It answers at once. Follow the work with GET /tasks/{id}.

    Starting twice gives you the same task.
    """
    count_step(db, owner, papers.find(db, owner, request.document_id), connection)
    papers.find(db, owner, request.document_id, lock=True)
    newest = select(Task).where(Task.document_id == request.document_id).order_by(Task.id.desc()).limit(1)
    task = db.scalar(newest)
    if task is None or agent.status(graph, task.id) in agent.FINISHED:
        task = Task(user_id=owner, document_id=request.document_id, your_name=request.your_name)
        db.add(task)
    return hand_over(db, task, graph, queue)


@app.get("/tasks")
def list_tasks(db: Database, owner: Owner, graph: Graph) -> list[TaskRow]:
    """Your 20 newest tasks."""
    tasks = db.scalars(select(Task).where(Task.user_id == owner).order_by(Task.id.desc()).limit(20))
    rows = []
    for task in tasks:
        changes = show_changes(db, task, agent.saved_state(graph, task.id))
        premium = next((change for change in changes if change.field == "premium"), None)
        rows.append(
            TaskRow(
                id=task.id,
                filename=task.document.filename,
                insurer=fact(task.document, "insurer"),
                policy_number=fact(task.document, "policy_number"),
                status=show_status(task, graph),
                old_premium=premium and premium.old.value,
                new_premium=premium and premium.new.value,
                created_at=task.created_at,
            )
        )
    return rows


@app.get("/tasks/{task_id}")
def get_task(task_id: int, db: Database, owner: Owner, graph: Graph) -> TaskOut:
    """See how far the agent is."""
    return show_task(db, find_task(db, owner, task_id), graph)


def explain_task(
    task_id: int, language: str, db: Database, owner: Owner, connection: Connection, graph: Graph, sarvam: Sarvam
) -> Spoken:
    """The result in one language. Only a new translation counts for the daily limit."""
    task = find_task(db, owner, task_id)
    changes = agent.saved_state(graph, task_id).get("changes")
    if language not in speaker.LANGUAGES or not changes:
        raise HTTPException(404, "There is nothing to explain in this language yet.")
    lines = speaker.sentences(changes, show_status(task, graph))
    saved = speaker.find(db, task_id, language, lines)
    if task.document.sample and not (saved and saved.audio):
        speaker.borrow(db, task_id, language, lines)
        saved = speaker.find(db, task_id, language, lines)
    if not saved:
        # Two times: when a number is wrong, the second model tries it too.
        price = 0 if language == "en-IN" else 2 * limits.TRANSLATED_LETTER * len(" ".join(lines))
        limits.use(db, owner, "sample" if task.document.sample else "request", price, connection)
    try:
        return speaker.explain(db, sarvam, task_id, language, lines)
    except SARVAM_ERRORS as error:
        raise sarvam_failed("translate the result", error) from error


Explained = Annotated[Spoken, Depends(explain_task)]


@app.get("/tasks/{task_id}/explain/{language}")
def explain(spoken: Explained) -> SpokenOut:
    """What changed, in your language."""
    return SpokenOut(language=spoken.language, text=spoken.text)


@app.get("/tasks/{task_id}/explain/{language}/audio")
def listen(
    spoken: Explained, request: Request, db: Database, owner: Owner, connection: Connection, sarvam: Sarvam
) -> Response:
    """The same text, read aloud."""
    if spoken.audio is None:
        sample = find_task(db, owner, spoken.task_id).document.sample
        price = limits.SPOKEN_LETTER * len(speaker.for_the_voice(spoken.text))
        limits.use(db, owner, "sample" if sample else "request", price, connection)
    try:
        audio = speaker.say(db, sarvam, spoken)
    except SARVAM_ERRORS as error:
        raise sarvam_failed("read the result aloud", error) from error
    headers = {"Cache-Control": "private, no-cache", "Vary": "Cookie", "Accept-Ranges": "bytes"}
    # Safari on an iPhone first asks for the first 2 bytes, and does not play when it gets everything.
    part = re.fullmatch(r"bytes=(\d+)-(\d*)", request.headers.get("range", ""))
    if not part or int(part[1]) >= len(audio):
        return Response(audio, media_type="audio/mpeg", headers=headers)
    first, last = int(part[1]), min(int(part[2] or len(audio)), len(audio) - 1)
    headers["Content-Range"] = f"bytes {first}-{last}/{len(audio)}"
    return Response(audio[first : last + 1], status_code=206, media_type="audio/mpeg", headers=headers)


@app.post("/tasks/{task_id}/continue")
def continue_task(task_id: int, db: Database, owner: TaskSpender, graph: Graph, queue: Queue) -> TaskOut:
    """Try again after an error. Finished steps do not run again."""
    return hand_over(db, find_task(db, owner, task_id, lock=True), graph, queue)


@app.post("/tasks/{task_id}/answer")
def answer_task(
    task_id: int, reply: AnswerIn, db: Database, owner: TaskSpender, graph: Graph, queue: Queue, sessions: Sessions
) -> TaskOut:
    """Answer the agent's question. It goes on from where it paused."""
    task = find_task(db, owner, task_id, lock=True)
    agent.answer(graph, task_id, reply.question_id, reply.answer, sessions)
    return hand_over(db, task, graph, queue)


@app.post("/tasks/{task_id}/redo")
def redo_task(task_id: int, db: Database, owner: TaskSpender, graph: Graph, queue: Queue) -> TaskOut:
    """You corrected a paper: look at everything again. An email that was already written is written again."""
    task = find_task(db, owner, task_id, lock=True)
    agent.redo(graph, task_id)
    return hand_over(db, task, graph, queue)


@app.put("/tasks/{task_id}/draft")
def change_draft(
    task_id: int, new: NewDraftIn, db: Database, owner: Owner, graph: Graph, queue: Queue
) -> TaskOut:
    """Change the email yourself. The new text needs a new approval."""
    task = find_task(db, owner, task_id, lock=True)
    agent.decide(graph, task_id, new.draft_version, {"draft": new.model_dump(include={"to", "subject", "body"})})
    return hand_over(db, task, graph, queue)


@app.post("/tasks/{task_id}/decision")
def decide(task_id: int, reply: DecisionIn, db: Database, owner: Owner, graph: Graph, queue: Queue) -> TaskOut:
    """Approve or reject the email. After "approved" it is sent, to the test inbox."""
    task = find_task(db, owner, task_id, lock=True)
    agent.decide(graph, task_id, reply.draft_version, {"decision": reply.decision})
    return hand_over(db, task, graph, queue)


def give_cookie(response: Response, db: Session, user: User) -> MeOut:
    response.set_cookie(
        "login",
        accounts.start_login(db, user.id),
        max_age=int(accounts.STAY_SIGNED_IN.total_seconds()),
        httponly=True,  # no JavaScript can read it, so a trick script on the page cannot steal it
        samesite="strict",  # other websites cannot make your browser use it
        secure=config.HTTPS_ONLY,
    )
    return MeOut(email=user.email)


def hand_over(
    db: Session, task: Task, graph: CompiledStateGraph, queue: Callable[[int], object]
) -> TaskOut:
    """Give the slow part to a worker and answer at once. What you did is already saved."""
    task.error = None
    db.commit()  # first give the lock back, because the worker needs it
    try:
        queue(task.id)
        db.refresh(task)
    except OperationalError:
        task.error = "The job queue does not answer. Is Redis running? Your progress is saved."
        db.commit()
    return show_task(db, task, graph)


def find_task(db: Session, owner: int, task_id: int, lock: bool = False) -> Task:
    # The lock makes a second click wait. key_share: other rows may still point to this task.
    task = db.get(Task, task_id, with_for_update={"key_share": True} if lock else None)
    if task is None or task.user_id != owner:
        raise HTTPException(404, f"Task {task_id} not found")
    return task


def fact(document: Document, name: str) -> str | None:
    return next((field.value for field in document.fields if field.name == name), None)


def show_changes(db: Session, task: Task, state: agent.State) -> list[ChangeOut]:
    """Every change with the two pages that prove it."""
    if not state.get("changes"):
        return []

    def proof(document_id: int, name: str) -> Proof:
        paper = papers.find(db, task.user_id, document_id)
        field = next(field for field in paper.fields if field.name == name)
        value = rupees(Decimal(field.value.replace(",", ""))) if name == "premium" else percent(Decimal(field.value))
        return Proof(document_id=paper.id, filename=paper.filename, page=field.page, value=value)

    return [
        ChangeOut(field=name, text=text, old=proof(state["old_id"], name), new=proof(state["new_id"], name))
        for name, text in state["changes"].items()
    ]


def show_status(task: Task, graph: CompiledStateGraph) -> str:
    status = agent.status(graph, task.id)
    if status in ("new", "unfinished"):  # there is work left, so a worker has it, or it went wrong
        return "failed" if task.error else "working"
    return status


def show_task(db: Session, task: Task, graph: CompiledStateGraph) -> TaskOut:
    state, status = agent.saved_state(graph, task.id), show_status(task, graph)
    return TaskOut(
        id=task.id,
        filename=task.document.filename,
        insurer=fact(task.document, "insurer"),
        policy_number=fact(task.document, "policy_number"),
        status=status,
        step=agent.next_step(graph, task.id),
        error=task.error,
        note=state.get("note"),
        new_document_id=task.document_id,
        old_document_id=state.get("old_id"),
        changes=show_changes(db, task, state),
        question=agent.waiting_for(graph, task.id) if status == "waiting_for_answer" else None,
        draft=state.get("draft"),
        draft_version=state.get("draft_version"),
        sent_at=state.get("sent_at"),
        follow_up_at=state.get("follow_up_at"),
        reply=state.get("reply"),
    )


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


def show(document: Document) -> DocumentOut:
    reasons = papers.reasons_to_confirm(document)
    return DocumentOut(
        id=document.id,
        filename=document.filename,
        status=document.status,
        pages=pages.count_pages(storage.file_path(document.stored_name)),
        safe=None if document.unsafe_score is None else document.safe,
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
