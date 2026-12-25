"""Put the sample papers in the database for a moment, so we can score search and answers."""

import json
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path

from sqlalchemy.orm import Session

from app.chunker import Page, split, title_of
from app.db import SessionLocal
from app.embedder import as_paper, embed
from app.models import Chunk, Document, User
from app.reader import read_text
from app.sarvam import get_client

SAMPLES = Path("samples")
PAGES = SAMPLES / "pages.json"


def load_pages() -> dict[str, list[Page]]:
    """The text of the samples. Read with Sarvam once (about Rs. 6), then kept in samples/pages.json."""
    if not PAGES.exists():
        client = get_client()
        files = sorted(SAMPLES.glob("*_old.pdf")) + sorted(SAMPLES.glob("*_new.pdf"))
        with ThreadPoolExecutor(max_workers=6) as pool:
            texts = pool.map(lambda file: read_text(client, file), files)
        saved = {file.stem: [asdict(page) for page in pages] for file, pages in zip(files, texts, strict=True)}
        PAGES.write_text(json.dumps(saved, indent=2, ensure_ascii=False) + "\n")
    return {name: [Page(**page) for page in pages] for name, pages in json.loads(PAGES.read_text()).items()}


@contextmanager
def samples_in_database() -> Iterator[tuple[Session, int]]:
    """Gives the database and the owner. Nothing is ever committed, so it all disappears at the end."""
    papers = load_pages()
    pieces = [(name, title_of(pages), piece) for name, pages in papers.items() for piece in split(pages)]
    vectors = embed([as_paper(title, piece.text) for _, title, piece in pieces])
    with SessionLocal() as db:
        owner = User(email="scores@localhost")
        db.add(owner)
        db.flush()
        documents = {name: Document(user_id=owner.id, filename=name, stored_name=f"score-{name}", unsafe_score=0) for name in papers}
        db.add_all(documents.values())
        for (name, _, piece), vector in zip(pieces, vectors, strict=True):
            documents[name].chunks.append(
                Chunk(user_id=owner.id, page=piece.page, text=piece.text, embedding=vector)
            )
        db.flush()
        yield db, owner.id
        db.rollback()
