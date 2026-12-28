"""The made-up papers of the button "No letter? Try a made-up one".

Every visitor uses the same two papers. So on the public server we do not pay Sarvam to read them again each time:
the real readings are saved in samples.json, made by scripts/save_samples.py. Everything after the reading is live.
"""

import json
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

from app import config
from app.models import Chunk, Document, DocumentField

FILE = Path(__file__).with_name("samples.json")


@lru_cache  # read the file only once
def readings() -> dict[str, dict]:
    return json.loads(FILE.read_text())


def fingerprint(content: bytes) -> str:
    """Two files have the same one only if every byte is the same. The name of a file could lie."""
    return sha256(content).hexdigest()


def is_sample(content: bytes) -> bool:
    return config.FREE_SAMPLES and fingerprint(content) in readings()


def fill(document: Document, content: bytes) -> None:
    """Put the saved reading into this paper, as if we had just read it."""
    reading = readings()[fingerprint(content)]
    document.fields = [DocumentField(**field) for field in reading["fields"]]
    document.chunks = [Chunk(user_id=document.user_id, **chunk) for chunk in reading["chunks"]]
    document.unsafe_score = reading["unsafe_score"]
    document.status, document.indexed = "read", True
