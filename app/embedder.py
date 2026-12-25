"""Turn text into 768 numbers. Texts with a similar meaning get similar numbers."""

from collections.abc import Callable

import httpx

from app import monitor
from app.sarvam import get_api_key

URL = "https://api.sarvam.ai/v2/embeddings"
MODEL = "embeddinggemma-2"
SIZE = 768
BATCH = 50  # texts per request

Embed = Callable[[list[str]], list[list[float]]]


def as_paper(title: str, text: str) -> str:
    """The model expects papers and questions to be marked differently."""
    return f"title: {title or 'none'} | text: {text}"


def as_question(question: str) -> str:
    return f"task: search result | query: {question}"


def embed(texts: list[str]) -> list[list[float]]:
    vectors = []
    for start in range(0, len(texts), BATCH):
        batch = texts[start : start + BATCH]
        with monitor.call("turn text into numbers", "embedding", model=MODEL, input=batch) as record:
            response = httpx.post(
                URL,
                headers={"api-subscription-key": get_api_key()},
                json={"model": MODEL, "input": batch},
                timeout=60,
            )
            response.raise_for_status()
            reply = response.json()
            record.update(output=f"{len(batch)} lists of {SIZE} numbers", **monitor.cost(MODEL, reply.get("usage")))
        rows = sorted(reply["data"], key=lambda row: row["index"])
        vectors += [row["embedding"] for row in rows]
    return vectors


def get_embedder() -> Embed:
    return embed
