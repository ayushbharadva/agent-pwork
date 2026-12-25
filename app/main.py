"""The API. Other programs, such as our future web app, talk to the project through this file.

Run: uv run --env-file .env uvicorn app.main:app --reload
Then open http://127.0.0.1:8000/docs
"""

from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import storage
from app.db import get_db
from app.models import Document

app = FastAPI(title="agent-pwork")
Database = Annotated[Session, Depends(get_db)]


class DocumentOut(BaseModel):
    id: int
    filename: str
    status: str


@app.post("/documents", status_code=201)
def upload(file: UploadFile, db: Database) -> DocumentOut:
    """Upload a policy or a renewal letter."""
    content = file.file.read(storage.MAX_BYTES + 1)  # never load a huge file into memory
    try:
        stored_name = storage.save_file(content)
    except storage.FileTooLarge as error:
        raise HTTPException(413, str(error)) from None
    except storage.WrongFileType as error:
        raise HTTPException(415, str(error)) from None

    document = Document(filename=file.filename or "unnamed", stored_name=stored_name)
    try:
        db.add(document)
        db.commit()
    except Exception:
        storage.file_path(stored_name).unlink()  # do not keep a file that no row points to
        raise
    return DocumentOut(id=document.id, filename=document.filename, status=document.status)
