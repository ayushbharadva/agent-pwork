"""The agent from the first click to the end, with a real database and a fake Sarvam."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from app.agent import build
from app.main import app, current_user, get_graph
from tests.fakes import MOTOR_EMAIL, upload, upload_and_read


def start(api, new="motor_new.pdf", old="motor_old.pdf"):
    if old:
        upload_and_read(api, old)
    return api.post("/tasks", json={"document_id": upload(api, name=new).json()["id"], "your_name": "R. Mehta"})


def test_one_run_goes_from_paper_to_draft(api):
    response = start(api)
    task = response.json()
    assert response.status_code == 201
    assert (task["status"], task["new_document_id"], task["old_document_id"]) == ("drafted", 2, 1)
    assert task["changes"][0].startswith("Premium went up by ₹1,400")
    assert task["draft"]["body"].endswith("Regards,\nR. Mehta")
    assert api.get("/tasks/1").json() == task


def test_after_an_error_only_the_failed_step_runs_again(api, sarvam, saver, monkeypatch):
    sarvam.reply = {"subject": "", "body": ""}
    failed = start(api)
    assert failed.status_code == 502
    assert "saved" in failed.json()["detail"]
    assert api.get("/tasks/1").json()["status"] == "unfinished"

    monkeypatch.setitem(app.dependency_overrides, get_graph, lambda: build(saver))  # like a restarted server
    sarvam.reply = MOTOR_EMAIL
    assert api.post("/tasks/1/continue").json()["status"] == "drafted"
    assert (sarvam.papers_read, sarvam.texts_read) == (2, 2)  # two papers, each read once


def test_a_trick_letter_is_blocked_before_any_email(api, sarvam):
    task = start(api, "motor_trick.pdf").json()
    assert task["status"] == "blocked"
    assert "motor_trick.pdf" in task["note"]
    assert (task["old_document_id"], task["draft"], sarvam.texts_written) == (None, None, 0)


def test_an_old_trick_letter_is_never_picked_as_last_years_paper(api):
    assert start(api, old="motor_trick.pdf").json()["old_document_id"] is None


def test_nothing_got_worse_means_no_email(api, sarvam):
    task = start(api, "home_new.pdf", "home_old.pdf").json()
    assert (task["status"], task["draft"]) == ("nothing_to_do", None)
    assert sarvam.texts_written == 0


def test_two_clicks_at_the_same_time_give_one_task(api, sarvam):
    upload_and_read(api, "motor_old.pdf")
    document_id = upload(api, name="motor_new.pdf").json()["id"]
    with ThreadPoolExecutor(2) as pool:
        clicks = list(pool.map(lambda _: api.post("/tasks", json={"document_id": document_id}).json(), range(2)))
    assert clicks[0] == clicks[1]
    assert sarvam.texts_written == 1


def test_another_user_cannot_see_or_start_my_task(api, monkeypatch):
    start(api)
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: 2)
    assert api.get("/tasks/1").status_code == 404
    assert api.post("/tasks/1/continue").status_code == 404
    assert api.post("/tasks", json={"document_id": 2}).status_code == 404
    # The old paper of another person is never used, even with the same policy number.
    task = api.post("/tasks", json={"document_id": upload(api, name="motor_new.pdf").json()["id"]}).json()
    assert task["old_document_id"] is None
