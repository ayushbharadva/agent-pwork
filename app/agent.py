"""The agent: a graph of small steps. After every step the progress is saved in PostgreSQL.

    read ─► check_safety ─► search ─► plan ─► prepare
                  │
                  └─► blocked: a paper gives orders to an AI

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
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from sarvamai import SarvamAI
from sqlalchemy import make_url
from sqlalchemy.orm import Session

from app import papers
from app.comparer import compare
from app.drafter import draft_email
from app.embedder import Embed


class State(TypedDict, total=False):
    """What the agent remembers. Only simple values, because it is saved after every step."""

    owner: int
    your_name: str | None
    new_id: int  # the renewal letter
    old_id: int | None  # last year's paper
    changes: list[str]
    draft: dict[str, str]
    outcome: str  # how it ended. Empty while there is work left
    note: str  # why it ended


@dataclass
class Tools:
    """What the steps need to do their work. This is not saved."""

    sarvam: SarvamAI
    embed: Embed
    sessions: Callable[[], Session]


def read(state: State, runtime: Runtime[Tools]) -> State:
    """Read the paper. This is free if it was read before."""
    tools = runtime.context
    with tools.sessions() as db:
        papers.read(db, state["owner"], state["new_id"], tools.sarvam, tools.embed)
    return {}


def check_safety(state: State, runtime: Runtime[Tools]) -> State:
    """Stop if the text gives orders to an AI."""
    with runtime.context.sessions() as db:
        paper = papers.check(db, state["owner"], state["new_id"], runtime.context.sarvam)
        if not paper.safe:
            return {"outcome": "blocked", "note": f"The text of {paper.filename} may give orders to an AI"}
    return {}


def search(state: State, runtime: Runtime[Tools]) -> State:
    """Find last year's paper: the other one with the same policy number."""
    with runtime.context.sessions() as db:
        found = papers.same_policy(db, papers.find(db, state["owner"], state["new_id"]))
        return {"old_id": found[0].id if len(found) == 1 else None}


def plan(state: State, runtime: Runtime[Tools]) -> State:
    """Decide what to do next. This is plain Python, so the same facts always give the same decision."""
    if state["old_id"] is None:
        return {"outcome": "stopped", "note": "I could not find one older paper for this policy"}
    with runtime.context.sessions() as db:
        try:
            changes = compare(*policies(db, state))
        except papers.NotReady as error:
            return {"outcome": "stopped", "note": str(error)}
    if not changes.worth_asking:
        return {"changes": changes.lines(), "outcome": "nothing_to_do", "note": "Nothing got worse"}
    return {"changes": changes.lines()}


def prepare(state: State, runtime: Runtime[Tools]) -> State:
    """Write the email."""
    with runtime.context.sessions() as db:
        changes = compare(*policies(db, state))
    draft = draft_email(runtime.context.sarvam, changes, state["your_name"])
    return {"draft": draft.model_dump(), "outcome": "drafted"}


def policies(db: Session, state: State):
    return [papers.to_policy(papers.find(db, state["owner"], state[key])) for key in ("old_id", "new_id")]


def unless_ended(next_step: str) -> Callable[[State], str]:
    return lambda state: END if state.get("outcome") else next_step


def build(saver: BaseCheckpointSaver) -> CompiledStateGraph:
    graph = StateGraph(State, context_schema=Tools)
    for step in (read, check_safety, search, plan, prepare):
        graph.add_node(step)
    graph.add_edge(START, "read")
    graph.add_edge("read", "check_safety")
    graph.add_conditional_edges("check_safety", unless_ended("search"), ["search", END])
    graph.add_edge("search", "plan")
    graph.add_conditional_edges("plan", unless_ended("prepare"), ["prepare", END])
    graph.add_edge("prepare", END)
    return graph.compile(checkpointer=saver)


FINISHED = ("drafted", "nothing_to_do", "stopped", "blocked")


def go_on(graph: CompiledStateGraph, task_id: int, first: State, tools: Tools) -> None:
    """Start a new task, or continue an unfinished one at the step where it stopped."""
    now = status(graph, task_id)
    if now in FINISHED:
        return
    # None means "continue from the saved progress". "sync" saves each step before the next one starts.
    graph.invoke(first if now == "new" else None, thread(task_id), context=tools, durability="sync")


def status(graph: CompiledStateGraph, task_id: int) -> str:
    snapshot = graph.get_state(thread(task_id))
    if not snapshot.next and not snapshot.values:
        return "new"
    return snapshot.values.get("outcome") or "unfinished"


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
