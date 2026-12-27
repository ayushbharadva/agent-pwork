"""Check an uploaded file and save it.

At home the papers are in the folder uploads/. On the server they are in S3, the file storage of Amazon, so they
survive when the machine breaks. A paper never changes, so a copy on our own disk is always right.
"""

import uuid
from functools import lru_cache
from pathlib import Path

import boto3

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
    if config.S3_BUCKET:
        s3().put_object(Bucket=config.S3_BUCKET, Key=stored_name, Body=content)
    write(config.UPLOAD_DIR / stored_name, content)
    return stored_name


def file_path(stored_name: str) -> Path:
    """The paper on our own disk. If it is only in S3, get it first."""
    path = config.UPLOAD_DIR / stored_name
    if config.S3_BUCKET and not path.exists():
        write(path, s3().get_object(Bucket=config.S3_BUCKET, Key=stored_name)["Body"].read())
    return path


def delete_file(stored_name: str) -> None:
    if config.S3_BUCKET:
        s3().delete_object(Bucket=config.S3_BUCKET, Key=stored_name)
    (config.UPLOAD_DIR / stored_name).unlink(missing_ok=True)


def write(path: Path, content: bytes) -> None:
    """First under another name, so nobody can see half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    unfinished = path.with_name(f"{path.name}.{uuid.uuid4().hex}")
    unfinished.write_bytes(content)
    unfinished.replace(path)


@lru_cache  # make one client and reuse it
def s3():
    """No key is needed here: on the server, the machine itself has the right to use the bucket."""
    return boto3.client("s3")
