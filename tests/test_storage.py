"""Papers in S3. The S3 here is a fake: a simple box of files."""

import io

import pytest

from app import config, storage
from tests.fakes import SAMPLES, upload

PAPER = (SAMPLES / "motor_old.pdf").read_bytes()


class FakeS3:
    def __init__(self):
        self.files = {}

    def put_object(self, Bucket, Key, Body):
        self.files[Bucket, Key] = Body

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO(self.files[Bucket, Key])}

    def delete_object(self, Bucket, Key):
        del self.files[Bucket, Key]


@pytest.fixture
def s3(monkeypatch, tmp_path):
    box = FakeS3()
    monkeypatch.setattr(config, "S3_BUCKET", "papers")
    monkeypatch.setattr(config, "UPLOAD_DIR", tmp_path / "copies")
    monkeypatch.setattr(storage, "s3", lambda: box)
    return box


def test_a_paper_goes_to_s3(s3):
    name = storage.save_file(PAPER)
    assert s3.files == {("papers", name): PAPER}


def test_a_new_machine_gets_the_paper_from_s3(s3):
    name = storage.save_file(PAPER)
    (config.UPLOAD_DIR / name).unlink()  # as on an empty machine
    assert storage.file_path(name).read_bytes() == PAPER
    assert [file.name for file in config.UPLOAD_DIR.iterdir()] == [name]  # no unfinished files


def test_a_refused_paper_does_not_stay_in_s3(api, s3, monkeypatch):
    monkeypatch.setattr(config, "MAX_PAGES", 1)
    monkeypatch.setattr("app.pages.count_pages", lambda path: 2)
    assert upload(api).status_code == 413
    assert s3.files == {}
