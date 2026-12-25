"""Record every run of the agent in Langfuse, so you can see each step, prompt, answer and cost.

    run        one job of the worker. All runs of one letter share a session
    └─ step    a step of the agent, such as "plan"
       └─ call something it used: a Sarvam model, or a tool such as send_email

Langfuse runs only on this computer. If it is off, or breaks, the agent works as before and records nothing.
"""

import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date
from functools import lru_cache, wraps
from typing import Any

import httpx
from langfuse import Langfuse, propagate_attributes

from app import config

log = logging.getLogger(__name__)

# Langfuse shows dollars. 93 rupees is the rate of 25 Dec 2026, so the dollars are not exact. The rupees are.
RUPEES_PER_DOLLAR = 93
RUPEES_PER_PAGE = {"document-ai-extract": 1.0, "document-ai-parse": 0.5}  # checked in December 2026

_recording: ContextVar[bool] = ContextVar("recording", default=False)


class Nothing:
    """Used when we do not record."""

    def update(self, **_: Any) -> None:
        pass


@lru_cache
def get_langfuse() -> Langfuse:
    return Langfuse(
        public_key=config.LANGFUSE_PUBLIC_KEY,
        secret_key=config.LANGFUSE_SECRET_KEY,
        base_url=config.LANGFUSE_URL,
        timeout=5,
    )


def is_running() -> bool:
    if not config.LANGFUSE_URL:
        return False
    try:
        return httpx.get(f"{config.LANGFUSE_URL}/api/public/health", timeout=1).is_success
    except httpx.HTTPError:
        log.warning("Langfuse is not running, so this run is not recorded")
        return False


@contextmanager
def run(name: str, session: str, given: Any) -> Iterator[Any]:
    """Everything that happens inside is recorded as one run."""
    if not is_running():
        yield Nothing()
        return
    token = _recording.set(True)
    try:
        with propagate_attributes(session_id=session, trace_name=name):
            with get_langfuse().start_as_current_observation(name=name, as_type="agent", input=given) as record:
                yield record
    finally:
        _recording.reset(token)
        get_langfuse().flush()  # send it now, so you can look at it at once


def step(function: Callable) -> Callable:
    """Record a step of the agent, with what it found out."""

    @wraps(function)
    def recorded(*args: Any, **kwargs: Any) -> Any:
        with call(function.__name__, "span") as record:
            result = function(*args, **kwargs)
            record.update(output=result)
            return result

    return recorded


@contextmanager
def call(name: str, kind: str, **details: Any) -> Iterator[Any]:
    """Record one call. Outside of a run, for example in a score, nothing is recorded."""
    if not _recording.get():
        yield Nothing()
        return
    with get_langfuse().start_as_current_observation(name=name, as_type=kind, **details) as record:
        yield record


def cost(model: str, usage: Any) -> dict[str, Any]:
    """What a call used and what it cost, in the form that Langfuse wants. Sarvam counts tokens or pages."""
    if usage is None or not _recording.get():
        return {}
    get = usage.get if isinstance(usage, dict) else lambda name: getattr(usage, name, None)
    if model in RUPEES_PER_PAGE:
        used = {"pages": get("pages_processed") or 0}
        rupees = used["pages"] * RUPEES_PER_PAGE[model]
    else:
        details = get("prompt_tokens_details")
        cached = getattr(details, "cached_tokens", None) or 0
        used = {
            "input": (get("prompt_tokens") or get("input_tokens") or 0) - cached,
            "cached_input": cached,
            "output": get("completion_tokens") or get("output_tokens") or 0,
        }
        price = prices(date.today()).get(model)
        if price is None:  # then show the tokens, and no wrong cost
            return {"usage_details": used}
        rupees = sum(count * (price.get(kind) or 0) for kind, count in used.items()) / 1_000_000
    return {
        "usage_details": used,
        "cost_details": {"total": rupees / RUPEES_PER_DOLLAR},
        "metadata": {"rupees": round(rupees, 5)},
    }


@lru_cache(maxsize=1)
def prices(_today: date) -> dict[str, dict]:
    """Rupees per million tokens. Sarvam publishes them, and they change, so we ask once a day."""
    try:
        models = httpx.get("https://api.sarvam.ai/v2/models", timeout=5).raise_for_status().json()["data"]
        return {model["id"]: model["pricing"] for model in models if model.get("pricing")}
    except (httpx.HTTPError, KeyError, ValueError):
        log.warning("Could not get the prices of Sarvam, so no cost is recorded")
        return {}
