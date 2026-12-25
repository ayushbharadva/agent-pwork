"""The agent: a graph of small steps. After every step the progress is saved in PostgreSQL.

    read ─► check_safety ─► search ─► plan ─► prepare
      ▲           │                    │
      │           └─► blocked          │
      └───────────── ask_you ◄─────────┘  a fact is missing

    prepare ─► approval ─► save_decision
                ▲    │
                └────┘ you changed the text, so you must approve again

It pauses at ask_you and approval. Nothing is sent: sending comes in Phase 7.

If a step fails or the server stops, we continue from that step. Finished steps do not run again.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TypedDict

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from langgraph.types import Command, interrupt
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from sarvamai import SarvamAI
from sqlalchemy import make_url
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app import papers
from app.comparer import compare
from app.drafter import draft_email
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
    draft: dict[str, str] | None
    draft_version: int  # goes up with every change of the text
    decision: str | None  # "approved" or "rejected"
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


def ask_you(state: State, runtime: Runtime[Tools]) -> State:
    """Pause with a question. The answer was already checked by check_answer."""
    question = state["question"]
    answer = interrupt(question)  # the first time, the run stops here. With your answer, it goes on
    if question["id"] == "claim":
        return {"made_claim": answer == "yes", "question": None}
    if question["id"] == "old_paper":
        return {"chosen_id": int(answer), "question": None}
    with runtime.context.sessions() as db:
        papers.confirm(db, state["owner"], question["document_id"], {question["field"]: answer})
    return {"question": None}


def prepare(state: State, runtime: Runtime[Tools]) -> State:
    """Write the email."""
    with runtime.context.sessions() as db:
        changes = compare(*policies(db, state))
    # A claim explains a lost discount. If the discount is fine after a correction, do not mention it.
    made_claim = state.get("made_claim") if changes.new_discount < changes.old_discount else None
    draft = draft_email(runtime.context.sarvam, changes, state["your_name"], made_claim)
    return {"draft": draft.model_dump(), "draft_version": state.get("draft_version", 0) + 1}


def approval(state: State) -> State:
    """Pause until you approve, reject or change the email."""
    choice = interrupt({"id": APPROVAL, "draft_version": state["draft_version"]})
    if new_draft := choice.get("draft"):
        return {"draft": new_draft, "draft_version": state["draft_version"] + 1, "decision": None}
    return {"decision": choice["decision"]}


def save_decision(state: State, runtime: Runtime[Tools]) -> State:
    """Write down what you decided, together with the exact text."""
    row = {key: state[key] for key in ("task_id", "draft_version", "decision")} | state["draft"]
    with runtime.context.sessions() as db:
        # If the server stopped right after saving, this step runs again and must not save twice.
        db.execute(insert(Approval).values(row).on_conflict_do_nothing())
        db.commit()
    return {"outcome": state["decision"]}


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
    for step in (read, check_safety, search, plan, ask_you, prepare, approval, save_decision):
        graph.add_node(step)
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
    graph.add_edge("save_decision", END)
    return graph.compile(checkpointer=saver)


FINISHED = ("approved", "rejected", "nothing_to_do", "blocked")
APPROVAL = "approval"


def go_on(graph: CompiledStateGraph, task_id: int, first: State, tools: Tools) -> None:
    """Start a new task, or continue an unfinished one at the step where it stopped."""
    now = status(graph, task_id)
    if now not in ("new", "unfinished"):
        return
    # None means "continue from the saved progress". "sync" saves each step before the next one starts.
    graph.invoke(first if now == "new" else None, thread(task_id), context=tools, durability="sync")


def decide(graph: CompiledStateGraph, task_id: int, draft_version: int, choice: dict, tools: Tools) -> None:
    """Your decision about the email: {"decision": "approved"}, {"decision": "rejected"} or {"draft": new text}."""
    pause = waiting_for(graph, task_id)
    if pause is None or pause["id"] != APPROVAL:
        raise NotWaiting("There is no email waiting for your approval")
    if pause["draft_version"] != draft_version:  # you were looking at an older text
        raise NotWaiting(f"The email has changed. Look at version {pause['draft_version']} first")
    graph.invoke(Command(resume=choice), thread(task_id), context=tools, durability="sync")


def redo(graph: CompiledStateGraph, task_id: int, tools: Tools) -> None:
    """A fact was corrected, so go back to the start. Finished work, such as reading, is not paid for again."""
    if waiting_for(graph, task_id) is None:
        raise NotWaiting("This task is not waiting for you, so it cannot start again")
    # Continue as if a question was just answered: after ask_you comes read.
    fresh = {"question": None, "changes": {}, "draft": None, "decision": None}
    graph.update_state(thread(task_id), fresh, as_node="ask_you")
    graph.invoke(None, thread(task_id), context=tools, durability="sync")


def answer(graph: CompiledStateGraph, task_id: int, question_id: str, text: str, tools: Tools) -> None:
    """Give your answer to the open question, and let the agent go on."""
    question = waiting_for(graph, task_id)
    if question is None or question["id"] == APPROVAL or question["id"] != question_id:  # for example, a second click
        raise NotWaiting("The agent is not waiting for an answer to this question")
    try:
        text = check_answer(saved_state(graph, task_id), question, text.strip(), tools)
    except (ValueError, papers.PaperNotFound) as error:
        raise WrongAnswer(str(error)) from None
    graph.invoke(Command(resume=text), thread(task_id), context=tools, durability="sync")


def check_answer(state: State, question: Question, text: str, tools: Tools) -> str:
    """Refuse an impossible answer before the agent sees it."""
    if question["id"] == "claim":
        if text.lower() not in question["options"]:
            raise ValueError("Answer yes or no")
        return text.lower()
    with tools.sessions() as db:
        if question["id"] == "old_paper":
            if not text.isdecimal() or int(text) == state["new_id"]:
                raise ValueError("Answer with the number of last year's paper")
            papers.find(db, state["owner"], int(text))
        else:
            paper = papers.find(db, state["owner"], question["document_id"])
            papers.refuse_wrong_values(paper, {question["field"]: text})
    return text


def waiting_for(graph: CompiledStateGraph, task_id: int) -> dict | None:
    pauses = graph.get_state(thread(task_id)).interrupts
    return pauses[0].value if pauses else None


def status(graph: CompiledStateGraph, task_id: int) -> str:
    snapshot = graph.get_state(thread(task_id))
    if not snapshot.next and not snapshot.values:
        return "new"
    if snapshot.interrupts:
        return "waiting_for_approval" if snapshot.interrupts[0].value["id"] == APPROVAL else "waiting_for_answer"
    return snapshot.values.get("outcome") or "unfinished"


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
