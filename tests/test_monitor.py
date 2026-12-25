"""What we record in Langfuse. Nothing is sent: the records go into a list."""

import json
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from langfuse import Langfuse
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app import config, monitor
from tests.fakes import upload
from tests.test_agent import decide, drafted, reply  # noqa: F401 (drafted is a fixture)

PRICE = {"sarvam-105b": {"input": 10.0, "cached_input": 0.25, "output": 25.0}}


@pytest.fixture
def records(monkeypatch):
    exporter = InMemorySpanExporter()
    client = Langfuse(
        public_key=f"pk-lf-{uuid4()}",  # Langfuse shares one client per key
        secret_key="sk-lf-test",
        base_url="http://test.invalid",
        span_exporter=exporter,
        tracer_provider=TracerProvider(),
    )
    monkeypatch.setattr(monitor, "is_running", lambda: True)
    monkeypatch.setattr(monitor, "get_langfuse", lambda: client)
    monkeypatch.setattr(monitor, "prices", lambda _: PRICE)

    def read():
        client.flush()
        return exporter.get_finished_spans()

    yield read
    client.shutdown()


def by_name(spans):
    return {span.name: span for span in spans}


def test_a_run_has_its_steps_calls_and_tools(api, records):
    for name in ("motor_old.pdf", "motor_new.pdf"):
        document = upload(api, name=name).json()["id"]
        api.post("/tasks", json={"document_id": document})
    spans = by_name(records())
    assert {"handle a letter", "read", "check_safety", "plan", "read the five fields", "look for tricks"} <= spans.keys()
    # The tree is right: the call belongs to its step, also when it runs in another thread.
    step, call = spans["check_safety"], spans["look for tricks"]
    assert call.parent.span_id == step.context.span_id
    assert step.context.trace_id == spans["handle a letter"].context.trace_id


def test_the_email_and_the_tool_are_recorded(drafted, records):  # noqa: F811
    decide(drafted, "approved")
    spans = by_name(records())
    assert {"save_decision", "send", "send_email", "set_reminder", "add_reminder"} <= spans.keys()
    assert "waiting_for_reply" in str(spans["handle a letter"].attributes)


def test_the_cost_comes_from_tokens_and_pages(monkeypatch, records):
    usage = SimpleNamespace(
        prompt_tokens=1_000_000, completion_tokens=100_000, prompt_tokens_details=SimpleNamespace(cached_tokens=200_000)
    )
    assert monitor.cost("sarvam-105b", usage) == {}  # not in a run
    with monitor.run("x", "y", None):
        found = monitor.cost("sarvam-105b", usage)
        assert found["usage_details"] == {"input": 800_000, "cached_input": 200_000, "output": 100_000}
        assert found["metadata"]["rupees"] == 8 + 0.05 + 2.5
        assert monitor.cost("document-ai-extract", SimpleNamespace(pages_processed=2))["metadata"]["rupees"] == 2
        assert "cost_details" not in monitor.cost("new-model", usage)  # no price: better no cost than a wrong one


def test_an_error_is_recorded_and_still_raised(records):
    with pytest.raises(ValueError, match="broken"), monitor.run("x", "y", None):
        with monitor.call("write text", "generation"):
            raise ValueError("broken")
    assert "broken" in json.dumps([str(span.status.description) for span in records()])


def test_without_langfuse_the_agent_just_works(api, monkeypatch):
    monkeypatch.setattr(config, "LANGFUSE_URL", "http://127.0.0.1:9")  # nobody answers there
    monkeypatch.setattr(monitor, "get_langfuse", lambda: pytest.fail("must not be used"))
    document = upload(api, name="motor_new.pdf").json()["id"]
    task = api.post("/tasks", json={"document_id": document}).json()
    assert task["status"] == "waiting_for_answer"


def test_without_prices_there_is_no_cost(monkeypatch):
    def down(*_, **__):
        raise httpx.ConnectError("no internet")

    monkeypatch.setattr(httpx, "get", down)
    monitor.prices.cache_clear()
    assert monitor.prices(None) == {}
    monitor.prices.cache_clear()
