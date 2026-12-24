"""Paper in, fields out. Uses Sarvam Document AI."""

import json
import time
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from sarvamai import SarvamAI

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
    job = client.doc_ai.extract(
        file=[(path.name, path.read_bytes(), FILE_TYPES[path.suffix.lower()])],
        schema=json.dumps(build_schema()),
        language="en-IN",
    )

    deadline = time.monotonic() + timeout
    while (status := client.doc_ai.get_status(job_id=job.job_id).status) not in FINISHED:
        if time.monotonic() > deadline:
            raise TimeoutError(f"{path.name}: still '{status}' after {timeout} seconds")
        time.sleep(wait)
    if status != "completed":
        raise RuntimeError(f"{path.name}: reading ended as '{status}'")

    results = client.doc_ai.get_results(job_id=job.job_id)
    return [to_field(name, results.result, results.annotations) for name in Policy.model_fields]


def to_field(name: str, result: dict, annotations: dict) -> ReadField:
    note = annotations.get(name) or {}
    sources = note.get("sources") or [{}]
    return ReadField(name, result.get(name), note.get("confidence") or 0.0, sources[0].get("page_num"))
