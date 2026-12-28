"""The kitchen: slow work runs here, so the API can answer at once. --beat also starts the timer.

Run: uv run --env-file .env celery -A app.jobs worker --pool threads --concurrency 4 --beat

A job is only the number of a task. Everything else, also your answers and approvals, is already saved in
PostgreSQL. So a job that runs twice does no harm, and a job that gets lost can simply be sent again.
"""

import logging
from pathlib import Path
from tempfile import gettempdir

from celery import Celery
from celery.signals import worker_ready
from langgraph.graph.state import CompiledStateGraph
from sqlalchemy import Select, func, select

from app import agent, config
from app.db import get_sessions
from app.embedder import get_embedder
from app.limits import LimitReached
from app.models import Approval, FollowUp, Task
from app.sarvam import get_client
from app.tool_client import ToolError, call_tool, connect

celery = Celery("agent-pwork", broker=config.REDIS_URL)
celery.conf.update(
    task_ignore_result=True,  # results are in PostgreSQL
    task_acks_late=True,  # a job leaves the queue only when it is finished
    worker_prefetch_multiplier=1,  # take one job at a time, so a free worker gets the next one
    broker_connection_retry_on_startup=True,
    # A job that is not finished after 2 minutes is given out again: its worker probably died.
    # If the first worker is only slow, the second one waits for the lock and then finds nothing to do.
    # throttle 1: look for such jobs every 10 seconds, not every 100.
    broker_transport_options={"visibility_timeout": 120, "unacked_restore_throttle": 1, "socket_connect_timeout": 2},
)


# The timer. The times to wait until are in PostgreSQL, not in the queue: a job that waits in the queue
# for 3 days would look like a dead one, and Redis would give it out again and again.
celery.conf.beat_schedule = {"look for due reminders": {"task": "app.jobs.start_follow_ups", "schedule": 60}}
celery.conf.beat_schedule_filename = str(Path(gettempdir()) / "agent-pwork-timer")


@worker_ready.connect
def start_tool_server(**_) -> None:
    """Start it before the first email, so nobody has to wait for it. If this fails, the first email tries again."""
    connect()


@celery.task
def start_follow_ups() -> None:
    with get_sessions()() as db:
        for task_id in db.scalars(due().with_only_columns(Approval.task_id).distinct()):
            run_task.delay(task_id)


@celery.task
def run_task(task_id: int) -> None:
    tools = agent.Tools(get_client(), get_embedder(), get_sessions(), call_tool)
    with agent.open_saver(config.DATABASE_URL) as saver:
        work(task_id, agent.build(saver), tools)


def work(task_id: int, graph: CompiledStateGraph, tools: agent.Tools) -> None:
    """Let the agent work until it needs you or is finished."""
    with tools.sessions() as db:
        # The lock makes a second job for this task wait. key_share: the agent's own steps may still
        # save rows that point to this task.
        task = db.get(Task, task_id, with_for_update={"key_share": True})
        if task is None:
            return
        follow_ups = db.scalars(due().where(Approval.task_id == task_id)).all()
        first = {"task_id": task.id, "owner": task.user_id, "new_id": task.document_id, "your_name": task.your_name}
        try:
            if follow_ups:
                agent.time_is_up(graph, task.id)
            agent.go_on(graph, task.id, first, tools)
            for follow_up in follow_ups:  # only now. After an error, the timer tries again
                follow_up.done = True
            task.error = None
        except Exception as error:  # whatever went wrong, you must see it on the screen
            logging.getLogger(__name__).exception("Task %s stopped", task_id)
            reason = str(error) if isinstance(error, ToolError | LimitReached) else "Something went wrong."
            task.error = f"{reason} Your progress is saved, so you can try again."
        db.commit()


def due() -> Select:
    """Sent emails for which it is time to look for a reply."""
    return select(FollowUp).join(Approval).where(FollowUp.done.is_(False), FollowUp.run_at <= func.now())
