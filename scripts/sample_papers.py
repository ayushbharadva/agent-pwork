"""The sample papers for the scores: what Sarvam read, and a database that holds them for a moment.

Reading costs about Rs. 60 for all 40 papers, so every result is saved in samples/. A paper is read again only
when its file or our question to Sarvam changes.
"""

import json
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from threading import Lock

from sqlalchemy.orm import Session

from app.chunker import Page, split, title_of
from app.db import SessionLocal
from app.embedder import as_paper, embed
from app.models import Chunk, Document, User
from app.reader import ReadField, build_schema, read_paper, read_text, tidy
from app.sarvam import get_client

SAMPLES = Path("samples")


def load_answers() -> dict[str, dict]:
    """File name: the correct five fields."""
    pairs = json.loads((SAMPLES / "answers.json").read_text()).values()
    return {pair[version]["file"]: pair[version]["fields"] for pair in pairs for version in ("old", "new")}


def load_readings() -> dict[str, list[ReadField]]:
    """The five fields of every normal paper, as Sarvam read them."""
    question = json.dumps(build_schema())
    saved = read_once(
        SAMPLES / "readings.json",
        list(load_answers()),
        question,
        lambda file: [asdict(field) for field in read_paper(get_client(), file)],
    )
    # tidy: so a better tidy() counts at once, without paying for a new reading.
    return {
        name: [ReadField(**{**field, "value": tidy(field["name"], field["value"])}) for field in fields]
        for name, fields in saved.items()
    }


def load_pages() -> dict[str, list[Page]]:
    """The text of every paper, also of the trick letters."""
    files = sorted(file.name for file in SAMPLES.iterdir() if file.suffix in (".pdf", ".jpg"))
    saved = read_once(
        SAMPLES / "pages.json", files, "", lambda file: [asdict(page) for page in read_text(get_client(), file)]
    )
    return {name: [Page(**page) for page in pages] for name, pages in saved.items()}


def read_once(store: Path, names: list[str], question: str, read: Callable[[Path], list]) -> dict[str, list]:
    """Use the saved results, and read only what is new or has changed."""
    saved = json.loads(store.read_text()) if store.exists() else {}
    keys = {name: sha256((SAMPLES / name).read_bytes() + question.encode()).hexdigest()[:16] for name in names}
    missing = [name for name in names if saved.get(name, {}).get("key") != keys[name]]
    lock = Lock()

    def read_and_save(name: str) -> None:
        result = read(SAMPLES / name)
        with lock:  # save each paper at once, so a crash later does not cost money
            saved[name] = {"key": keys[name], "result": result}
            ordered = {name: saved[name] for name in sorted(saved)}
            store.write_text(json.dumps(ordered, indent=1, ensure_ascii=False) + "\n")

    if missing:
        print(f"Reading {len(missing)} papers with Sarvam. This is saved in {store}")
        with ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(read_and_save, missing))
    return {name: saved[name]["result"] for name in names}


@contextmanager
def samples_in_database() -> Iterator[tuple[Session, int]]:
    """Gives the database and the owner. Nothing is ever committed, so it all disappears at the end."""
    papers = {name: pages for name, pages in load_pages().items() if "_trick" not in name}
    pieces = [(name, title_of(pages), piece) for name, pages in papers.items() for piece in split(pages)]
    vectors = embed([as_paper(title, piece.text) for _, title, piece in pieces])
    with SessionLocal() as db:
        owner = User(email="scores@localhost", password_hash="-")
        db.add(owner)
        db.flush()
        documents = {
            name: Document(user_id=owner.id, filename=name.split(".")[0], stored_name=f"score-{name}", unsafe_score=0)
            for name in papers
        }
        db.add_all(documents.values())
        for (name, _, piece), vector in zip(pieces, vectors, strict=True):
            documents[name].chunks.append(
                Chunk(user_id=owner.id, page=piece.page, text=piece.text, embedding=vector)
            )
        db.flush()
        yield db, owner.id
        db.rollback()
