"""Paper in, fields and text out. Uses Sarvam Document AI."""

import json
import re
import time
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from sarvamai import SarvamAI

from app import monitor
from app.chunker import Page
from app.policy import Policy

FINISHED = {"completed", "partially_completed", "failed", "rejected"}
JSON_TYPES = {str: "string", Decimal: "number", date: "string"}
FILE_TYPES = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}


@dataclass(frozen=True)
class ReadField:
    name: str
    value: str | int | float | None  # None means "not found in the paper"
    confidence: float  # 0 to 1
    page: int | None  # where it was found


def build_schema() -> dict:
    """Turn the Policy model into the question we send to Document AI."""
    return {
        "type": "object",
        "properties": {
            name: {"type": JSON_TYPES[field.annotation], "description": field.description}
            for name, field in Policy.model_fields.items()
        },
    }


def read_paper(client: SarvamAI, path: Path, timeout: float = 180, wait: float = 2) -> list[ReadField]:
    """Start a reading job, wait until it finishes, and return the five fields."""
    model = "document-ai-extract"
    with monitor.call("read the five fields", "generation", model=model, input=path.name) as record:
        job = client.doc_ai.extract(file=[to_upload(path)], schema=json.dumps(build_schema()), language="en-IN")
        results = wait_for(client, job.job_id, path.name, timeout, wait)
        fields = [to_field(name, results.result, results.annotations) for name in Policy.model_fields]
        output = {field.name: f"{field.value} ({field.confidence:.0%} sure)" for field in fields}
        record.update(output=output, **monitor.cost(model, getattr(results, "usage", None)))
    return fields


def read_text(client: SarvamAI, path: Path, timeout: float = 180, wait: float = 2) -> list[Page]:
    """Get all the text of a paper, page by page. We search in this text later."""
    model = "document-ai-parse"
    with monitor.call("read all the text", "generation", model=model, input=path.name) as record:
        job = client.doc_ai.parse(file=[to_upload(path)], language="en-IN", output_format="md")
        results = wait_for(client, job.job_id, path.name, timeout, wait)
        pages = to_pages(results)
        record.update(output=[page.blocks for page in pages], **monitor.cost(model, getattr(results, "usage", None)))
    return pages


def to_pages(results) -> list[Page]:
    return [
        Page(
            number=page.page_num,
            blocks=[block.text for block in sorted(page.blocks or [], key=lambda b: b.reading_order or 0) if block.text],
        )
        for document in results.documents
        for page in document.pages or []
    ]


def to_upload(path: Path) -> tuple[str, bytes, str]:
    return path.name, path.read_bytes(), FILE_TYPES[path.suffix.lower()]


def wait_for(client: SarvamAI, job_id: str, name: str, timeout: float, wait: float):
    """Ask Sarvam every few seconds until the job is done, then return its results."""
    deadline = time.monotonic() + timeout
    while (status := client.doc_ai.get_status(job_id=job_id).status) not in FINISHED:
        if time.monotonic() > deadline:
            raise TimeoutError(f"{name}: still '{status}' after {timeout} seconds")
        time.sleep(wait)
    if status != "completed":
        raise RuntimeError(f"{name}: reading ended as '{status}'")
    return client.doc_ai.get_results(job_id=job_id)


def to_field(name: str, result: dict, annotations: dict) -> ReadField:
    note = annotations.get(name) or {}
    sources = note.get("sources") or [{}]
    return ReadField(name, tidy(name, result.get(name)), note.get("confidence") or 0.0, sources[0].get("page_num"))


def tidy(name: str, value):
    """Letters say "Your policy HL-20815 ends on ...", and Sarvam often takes the first words too."""
    if name == "policy_number" and isinstance(value, str):
        return re.sub(r"^(your\s+)?policy(\s+(number|no\.?))?\s*:?\s+(?=\S)", "", value.strip(), flags=re.IGNORECASE)
    return value
