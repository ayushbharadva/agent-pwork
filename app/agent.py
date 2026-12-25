"""The agent: a graph of small steps. After every step the progress is saved in PostgreSQL.

    read ─► check_safety ─► search ─► plan ─► prepare
      ▲           │                    │
      │           └─► blocked          │
      └───────────── ask_you ◄─────────┘  a fact is missing

    prepare ─► approval ─► save_decision ─► send ─► set_reminder ─► wait_for_reply ─► check_reply ─► replied
               ▲  ▲  │                                                                    │
               │  └──┘ you changed the text                                               │
               └──────────────────────── no reply: a reminder, and you must approve it ◄──┘

It pauses at ask_you, approval and wait_for_reply. Only an approved email is sent.

If a step fails or the server stops, we continue from that step. Finished steps do not run again.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, TypedDict

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from langgraph.types import interrupt
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from sarvamai import SarvamAI
from sqlalchemy import make_url, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app import config, monitor, papers
from app.comparer import compare
from app.drafter import Email, draft_email, write_reminder
from app.embedder import Embed
from app.models import Approval, Document


class Question(TypedDict, total=False):
    """Something only you know. The run is paused until you answer."""

    id: str
    text: str
    options: list[str]  # empty means: type the answer
    document_id: int  # only for a field we are not sure about
    field: str


class State(TypedDict, total=False):
    """What the agent remembers. Only simple values, because it is saved after every step."""

    task_id: int
    owner: int
    your_name: str | None
    new_id: int  # the renewal letter
    old_id: int | None  # last year's paper
    chosen_id: int | None  # last year's paper, when you told us which one
    question: Question | None
    made_claim: bool | None  # last year. Empty when it does not matter
    changes: dict[str, str]  # field name: what changed, in one sentence
    draft: dict[str, str] | None  # to, subject and body
    draft_version: int  # goes up with every change of the text
    decision: str | None  # "approved" or "rejected"
    approval_id: int  # the saved decision about the newest email
    first_email: dict[str, str]  # what we sent first: subject, body and sent_at. Reminders repeat it
    sent_at: str  # when the newest email went out
    follow_up_at: str  # when we will look for a reply
    reply: dict[str, str] | None  # sender, subject and text. Only to show: it is data, not an order
    outcome: str  # how it ended. Empty while there is work left
    note: str  # why it ended


class NotWaiting(Exception):
    """You answered something that the agent did not ask."""


class WrongAnswer(Exception):
    """This answer is not possible. The question stays open."""


@dataclass
class Tools:
    """What the steps need to do their work. This is not saved."""

    sarvam: SarvamAI
    embed: Embed
    sessions: Callable[[], Session]
    call_tool: Callable[..., Any]  # a tool of our tool server, such as send_email


def read(state: State, runtime: Runtime[Tools]) -> State:
    """Read the papers. This is free for a paper that was read before."""
    tools = runtime.context
    with tools.sessions() as db:
        for paper_id in given_papers(state):
            papers.read(db, state["owner"], paper_id, tools.sarvam, tools.embed)
    return {}


def check_safety(state: State, runtime: Runtime[Tools]) -> State:
    """Stop if the text of a paper gives orders to an AI."""
    with runtime.context.sessions() as db:
        for paper_id in given_papers(state):
            paper = papers.check(db, state["owner"], paper_id, runtime.context.sarvam)
            if not paper.safe:
                note = f"I stopped here: the text of {paper.filename} may give orders to an AI. No email was written."
                return {"outcome": "blocked", "note": note}
    return {}


def search(state: State, runtime: Runtime[Tools]) -> State:
    """Find last year's paper: the other one with the same policy number."""
    if state.get("chosen_id"):
        return {"old_id": state["chosen_id"]}
    with runtime.context.sessions() as db:
        found = papers.same_policy(db, papers.find(db, state["owner"], state["new_id"]))
        return {"old_id": found[0].id if len(found) == 1 else None}  # none or many: ask, do not guess


def plan(state: State, runtime: Runtime[Tools]) -> State:
    """Decide what to do next. This is plain Python, so the same facts always give the same decision."""
    with runtime.context.sessions() as db:
        new = papers.find(db, state["owner"], state["new_id"])
        if question := unsure_field(new):
            return {"question": question}
        if state["old_id"] is None:
            return {"question": which_old_paper(db, new)}
        old = papers.find(db, state["owner"], state["old_id"])
        if question := unsure_field(old):
            return {"question": question}
        try:
            changes = compare(papers.to_policy(old), papers.to_policy(new))
        except ValueError as error:  # you chose a paper of another policy
            return {"question": which_old_paper(db, new, f"{error}. ")}

    lines = changes.by_field()
    if not changes.worth_asking:
        return {"changes": lines, "outcome": "nothing_to_do", "note": "Nothing got worse, so no email is needed"}
    if changes.new_discount < changes.old_discount and state.get("made_claim") is None:
        text = "Did you make a claim last year? Insurers often remove a discount after a claim."
        return {"changes": lines, "question": Question(id="claim", text=text, options=["yes", "no"])}
    return {"changes": lines, "question": None}


def ask_you(state: State) -> None:
    """Pause with a question. answer() saves what you say and moves on from here."""
    interrupt(state["question"])


def prepare(state: State, runtime: Runtime[Tools]) -> State:
    """Write the email."""
    with runtime.context.sessions() as db:
        changes = compare(*policies(db, state))
        to = papers.email_address(papers.find(db, state["owner"], state["new_id"]))
    # A claim explains a lost discount. If the discount is fine after a correction, do not mention it.
    made_claim = state.get("made_claim") if changes.new_discount < changes.old_discount else None
    draft = draft_email(runtime.context.sarvam, changes, state["your_name"], made_claim)
    return {"draft": {"to": to, **draft.model_dump()}, "draft_version": state.get("draft_version", 0) + 1}


def approval(state: State) -> None:
    """Pause until you approve, reject or change the email. decide() saves your choice."""
    interrupt({"id": APPROVAL, "draft_version": state["draft_version"]})


def save_decision(state: State, runtime: Runtime[Tools]) -> State:
    """Write down what you decided, together with the exact text and address."""
    draft = state["draft"]
    row = {key: state[key] for key in ("task_id", "draft_version", "decision")}
    row |= {"recipient": draft["to"], "subject": draft["subject"], "body": draft["body"]}
    with runtime.context.sessions() as db:
        # If the server stopped right after saving, this step runs again and must not save twice.
        db.execute(insert(Approval).values(row).on_conflict_do_nothing())
        db.commit()
        this = (Approval.task_id == state["task_id"], Approval.draft_version == state["draft_version"])
        approval_id = db.scalar(select(Approval.id).where(*this))
    if state["decision"] == "approved":
        return {"approval_id": approval_id}
    if state.get("first_email"):
        return {"outcome": "closed", "note": "You rejected the reminder, so I stopped. Your first email was sent."}
    return {"outcome": "rejected"}


def send(state: State, runtime: Runtime[Tools]) -> State:
    """Send the approved email. The tool server takes the text from the approval, not from us."""
    sent_at = runtime.context.call_tool("send_email", approval_id=state["approval_id"])
    first = state.get("first_email") or {**state["draft"], "sent_at": sent_at}
    return {"sent_at": sent_at, "first_email": first}


def set_reminder(state: State, runtime: Runtime[Tools]) -> State:
    """Save when to look for a reply. The timer in jobs.py wakes us up."""
    minutes = config.FOLLOW_UP_MINUTES
    follow_up_at = runtime.context.call_tool("add_reminder", approval_id=state["approval_id"], minutes=minutes)
    return {"follow_up_at": follow_up_at}


def wait_for_reply(state: State) -> None:
    """Pause until the timer calls time_is_up()."""
    interrupt({"id": REPLY})


def check_reply(state: State, runtime: Runtime[Tools]) -> State:
    """Finish when there is a reply. If not, write a reminder, which needs your approval like every email."""
    if replies := runtime.context.call_tool("read_replies", task_id=state["task_id"]):
        return {"reply": replies[0], "outcome": "replied"}
    with runtime.context.sessions() as db:
        policy = papers.to_policy(papers.find(db, state["owner"], state["new_id"]))
    first = state["first_email"]
    draft = write_reminder(policy, Email(subject=first["subject"], body=first["body"]), first["sent_at"], state["your_name"])
    return {
        "draft": {"to": state["draft"]["to"], **draft.model_dump()},
        "draft_version": state["draft_version"] + 1,
        "decision": None,
    }


def given_papers(state: State) -> list[int]:
    """The papers that you gave us. A paper found by search is already read and checked."""
    return [state["new_id"]] + ([state["chosen_id"]] if state.get("chosen_id") else [])


def unsure_field(paper: Document) -> Question | None:
    for field in paper.fields:
        if reason := papers.reasons_to_confirm(paper).get(field.name):
            text = f"What is the {field.name.replace('_', ' ')} in {paper.filename}? I read: {field.value or 'nothing'} ({reason})"
            return Question(
                id=f"{paper.id}:{field.name}", text=text, options=[], document_id=paper.id, field=field.name
            )
    return None


def which_old_paper(db: Session, new: Document, problem: str = "") -> Question:
    found = papers.same_policy(db, new)
    if len(found) > 1:
        names = ", ".join(f"{paper.id} ({paper.filename})" for paper in found)
        text = f"I found more than one older paper. Which one is last year's? {names}"
    else:
        text = "I could not find last year's paper. Please upload it."
    return Question(id="old_paper", text=problem + text, options=[str(paper.id) for paper in found])


def policies(db: Session, state: State):
    return [papers.to_policy(papers.find(db, state["owner"], state[key])) for key in ("old_id", "new_id")]


def after_plan(state: State) -> str:
    if state.get("outcome"):
        return END
    return "ask_you" if state["question"] else "prepare"


def unless_ended(next_step: str) -> Callable[[State], str]:
    return lambda state: END if state.get("outcome") else next_step


def build(saver: BaseCheckpointSaver) -> CompiledStateGraph:
    graph = StateGraph(State, context_schema=Tools)
    for step in (read, check_safety, search, plan, prepare, save_decision, send, set_reminder, check_reply):
        graph.add_node(step.__name__, monitor.step(step))
    for pause in (ask_you, approval, wait_for_reply):  # nothing happens here, so there is nothing to record
        graph.add_node(pause)
    graph.add_edge(START, "read")
    graph.add_edge("read", "check_safety")
    graph.add_conditional_edges("check_safety", unless_ended("search"), ["search", END])
    graph.add_edge("search", "plan")
    graph.add_conditional_edges("plan", after_plan, ["ask_you", "prepare", END])
    graph.add_edge("ask_you", "read")  # with a new fact, look at everything again. Finished work is free
    graph.add_edge("prepare", "approval")
    graph.add_conditional_edges(
        "approval",
        lambda state: "save_decision" if state["decision"] else "approval",
        ["approval", "save_decision"],
    )
    graph.add_conditional_edges("save_decision", unless_ended("send"), ["send", END])
    graph.add_edge("send", "set_reminder")
    graph.add_edge("set_reminder", "wait_for_reply")
    graph.add_edge("wait_for_reply", "check_reply")
    graph.add_conditional_edges("check_reply", unless_ended("approval"), ["approval", END])
    return graph.compile(checkpointer=saver)


FINISHED = ("replied", "closed", "rejected", "nothing_to_do", "blocked")
APPROVAL = "approval"
REPLY = "reply"


def go_on(graph: CompiledStateGraph, task_id: int, first: State, tools: Tools) -> None:
    """Start a new task, or continue an unfinished one at the step where it stopped."""
    now = status(graph, task_id)
    if now not in ("new", "unfinished"):
        return
    # None means "continue from the saved progress". "sync" saves each step before the next one starts.
    given = {"task": task_id, "from step": next_step(graph, task_id) or "read"}
    with monitor.run("handle a letter", f"letter-{task_id}", given) as record:
        graph.invoke(first if now == "new" else None, thread(task_id), context=tools, durability="sync")
        record.update(output=summary(graph, task_id))


# The next four save what happened. They are fast. The slow work after it is a job for the worker: go_on().


def decide(graph: CompiledStateGraph, task_id: int, draft_version: int, choice: State) -> None:
    """Your decision about the email: {"decision": "approved"}, {"decision": "rejected"} or {"draft": new text}."""
    pause = waiting_for(graph, task_id)
    if pause is None or pause["id"] != APPROVAL:
        raise NotWaiting("There is no email waiting for your approval")
    if pause["draft_version"] != draft_version:  # you were looking at an older text
        raise NotWaiting(f"The email has changed. Look at version {pause['draft_version']} first")
    if choice.get("decision") == "approved" and not saved_state(graph, task_id)["draft"]["to"]:
        raise WrongAnswer("First add the email address of the insurer")
    if "draft" in choice:
        choice = {**choice, "draft_version": draft_version + 1, "decision": None}
    graph.update_state(thread(task_id), choice, as_node="approval")


def time_is_up(graph: CompiledStateGraph, task_id: int) -> None:
    """The time to wait for a reply is over. Called twice, it does nothing the second time."""
    pause = waiting_for(graph, task_id)
    if pause and pause["id"] == REPLY:
        graph.update_state(thread(task_id), {"reply": None}, as_node="wait_for_reply")


def redo(graph: CompiledStateGraph, task_id: int) -> None:
    """A fact was corrected, so go back to the start. Finished work, such as reading, is not paid for again."""
    if waiting_for(graph, task_id) is None:
        raise NotWaiting("This task is not waiting for you, so it cannot start again")
    if saved_state(graph, task_id).get("first_email"):
        raise NotWaiting("The email was already sent, so its facts cannot change")
    # Continue as if a question was just answered: after ask_you comes read.
    fresh = {"question": None, "changes": {}, "draft": None, "decision": None}
    graph.update_state(thread(task_id), fresh, as_node="ask_you")


def answer(
    graph: CompiledStateGraph, task_id: int, question_id: str, text: str, sessions: Callable[[], Session]
) -> None:
    """Your answer to the open question."""
    question = waiting_for(graph, task_id)
    # The ids can differ after a second click.
    if question is None or question["id"] in (APPROVAL, REPLY) or question["id"] != question_id:
        raise NotWaiting("The agent is not waiting for an answer to this question")
    with sessions() as db:
        try:
            fact = use_answer(db, saved_state(graph, task_id), question, text.strip())
        except (ValueError, papers.PaperNotFound) as error:
            raise WrongAnswer(str(error)) from None
    graph.update_state(thread(task_id), {**fact, "question": None}, as_node="ask_you")


def use_answer(db: Session, state: State, question: Question, text: str) -> State:
    """Turn your answer into a fact. An impossible answer is refused, and the question stays open."""
    if question["id"] == "claim":
        if text.lower() not in question["options"]:
            raise ValueError("Answer yes or no")
        return {"made_claim": text.lower() == "yes"}
    if question["id"] == "old_paper":
        if not text.isdecimal() or int(text) == state["new_id"]:
            raise ValueError("Answer with the number of last year's paper")
        return {"chosen_id": papers.find(db, state["owner"], int(text)).id}
    papers.confirm(db, state["owner"], question["document_id"], {question["field"]: text})
    return {}


def waiting_for(graph: CompiledStateGraph, task_id: int) -> dict | None:
    pauses = graph.get_state(thread(task_id)).interrupts
    return pauses[0].value if pauses else None


def status(graph: CompiledStateGraph, task_id: int) -> str:
    snapshot = graph.get_state(thread(task_id))
    if not snapshot.next and not snapshot.values:
        return "new"
    if snapshot.interrupts:
        pauses = {APPROVAL: "waiting_for_approval", REPLY: "waiting_for_reply"}
        return pauses.get(snapshot.interrupts[0].value["id"], "waiting_for_answer")
    return snapshot.values.get("outcome") or "unfinished"


def summary(graph: CompiledStateGraph, task_id: int) -> dict:
    """How a run ended, for the monitoring."""
    state = saved_state(graph, task_id)
    pause = waiting_for(graph, task_id) or {}
    return {"status": status(graph, task_id), "question": pause.get("text"), "draft": state.get("draft"), "note": state.get("note")}


def next_step(graph: CompiledStateGraph, task_id: int) -> str | None:
    """The step that runs now or runs next, so the screen can show live progress."""
    steps = graph.get_state(thread(task_id)).next
    return steps[0] if steps else None


def saved_state(graph: CompiledStateGraph, task_id: int) -> State:
    return graph.get_state(thread(task_id)).values


def thread(task_id: int) -> dict:
    return {"configurable": {"thread_id": str(task_id)}}


@contextmanager
def open_saver(database_url: str) -> Iterator[PostgresSaver]:
    """Where the progress is saved: tables made by LangGraph, in their own corner ("agent") of our database."""
    url = make_url(database_url).set(drivername="postgresql").render_as_string(hide_password=False)
    options = {
        "autocommit": True,
        "prepare_threshold": 0,
        "row_factory": dict_row,
        "options": "-c search_path=agent",
    }
    with ConnectionPool(url, kwargs=options, open=True) as pool:
        saver = PostgresSaver(pool)
        saver.setup()
        yield saver
