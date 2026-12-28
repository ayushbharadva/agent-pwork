"""Save how Sarvam read the two sample papers of the web app, so that visitors do not cost us a new reading.

First handle both papers at home, in the web app. Then run:  uv run python -m scripts.save_samples
Do it again after a change of these papers, or of what we read from a paper.
"""

import json
from pathlib import Path

from sqlalchemy import select

from app import storage
from app.db import get_sessions
from app.models import Document
from app.samples import FILE, fingerprint

PAPERS = Path("web/public/samples")

if __name__ == "__main__":
    readings = {}
    with get_sessions()() as db:
        for path in sorted(PAPERS.iterdir()):
            newest = select(Document).where(Document.filename == path.name, Document.indexed).order_by(Document.id.desc())
            document = next(
                each for each in db.scalars(newest) if storage.file_path(each.stored_name).read_bytes() == path.read_bytes()
            )
            readings[fingerprint(path.read_bytes())] = {
                "filename": path.name,
                "unsafe_score": document.unsafe_score,
                "fields": [
                    {"name": each.name, "value": each.value, "confidence": each.confidence, "page": each.page}
                    for each in document.fields
                ],
                "chunks": [
                    {"page": each.page, "text": each.text, "embedding": [round(float(n), 6) for n in each.embedding]}
                    for each in document.chunks
                ],
            }
    FILE.write_text(json.dumps(readings, ensure_ascii=False) + "\n")
    print(f"Saved {len(readings)} papers in {FILE}")
