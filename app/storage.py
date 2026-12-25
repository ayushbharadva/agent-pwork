"""Check an uploaded file and save it on disk."""

import uuid
from pathlib import Path

from app import config

MAX_BYTES = 10 * 1024 * 1024  # 10 MB

# The first bytes of a file show what it really is. A file name can lie.
FIRST_BYTES = {b"%PDF-": ".pdf", b"\xff\xd8\xff": ".jpg", b"\x89PNG\r\n\x1a\n": ".png"}


class FileTooLarge(ValueError):
    pass


class WrongFileType(ValueError):
    pass


def save_file(content: bytes) -> str:
    """Save the file under a new random name and return that name."""
    if len(content) > MAX_BYTES:
        raise FileTooLarge(f"The file is larger than {MAX_BYTES // 1024 // 1024} MB")
    ending = next((ending for start, ending in FIRST_BYTES.items() if content.startswith(start)), None)
    if ending is None:
        raise WrongFileType("Only PDF, JPG and PNG files are allowed")

    # We never use the uploaded name on disk: "../../secret.pdf" could escape the folder.
    stored_name = f"{uuid.uuid4().hex}{ending}"
    config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    file_path(stored_name).write_bytes(content)
    return stored_name


def file_path(stored_name: str) -> Path:
    return config.UPLOAD_DIR / stored_name
