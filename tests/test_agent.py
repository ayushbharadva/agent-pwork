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


def reply(api, answer, question_id=None):
    question_id = question_id or api.get("/tasks/1").json()["question"]["id"]
    return api.post("/tasks/1/answer", json={"question_id": question_id, "answer": answer})


def test_one_run_goes_from_paper_to_draft(api):
    assert start(api).status_code == 201
    task = reply(api, "no").json()
    assert (task["status"], task["new_document_id"], task["old_document_id"]) == ("drafted", 2, 1)
    assert task["changes"][0].startswith("Premium went up by ₹1,400")
    assert task["draft"]["body"].endswith("Regards,\nR. Mehta")
    assert api.get("/tasks/1").json() == task


def test_after_an_error_only_the_failed_step_runs_again(api, sarvam, saver, monkeypatch):
    sarvam.reply = {"subject": "", "body": ""}
    start(api)
    failed = reply(api, "no")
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
    assert (sarvam.papers_read, sarvam.texts_read, sarvam.texts_checked) == (2, 2, 2)


def test_another_user_cannot_see_or_start_my_task(api, monkeypatch):
    start(api)
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: 2)
    assert api.get("/tasks/1").status_code == 404
    assert api.post("/tasks/1/continue").status_code == 404
    assert reply(api, "no", "claim").status_code == 404
    assert api.post("/tasks", json={"document_id": 2}).status_code == 404
    # The old paper of another person is never used, even with the same policy number.
    task = api.post("/tasks", json={"document_id": upload(api, name="motor_new.pdf").json()["id"]}).json()
    assert task["old_document_id"] is None


# Questions


def test_it_asks_about_a_claim_when_the_discount_is_gone(api, sarvam):
    task = start(api).json()
    assert task["status"] == "waiting_for_answer"
    assert task["question"]["text"].startswith("Did you make a claim last year?")
    assert sarvam.texts_written == 0  # it does not write before it knows


@pytest.mark.parametrize(
    ("answer", "sentence"), [("no", "I did not make a claim last year."), ("Yes", "I made a claim last year. Please")]
)
def test_your_answer_is_in_the_email(api, answer, sentence):
    start(api)
    assert sentence in reply(api, answer).json()["draft"]["body"]


def test_no_claim_question_when_the_discount_is_the_same(api, sarvam):
    sarvam.reply = {"subject": "HL-20815", "body": "HL-20815 went from ₹14,500 to ₹15,950. Why?"}
    task = start(api, "health_new.pdf", "health_old.pdf").json()
    assert task["question"] is None
    assert "claim" not in task["draft"]["body"]


def test_it_asks_about_a_field_it_is_not_sure_of(api, sarvam):
    upload_and_read(api, "motor_old.pdf")
    sarvam.confidence = 0.79
    question = start(api, old=None).json()["question"]
    assert question["id"] == "2:insurer"
    assert "Suraksha Motor Insurance (only 79% sure)" in question["text"]
    for value in ("Suraksha Motor Insurance", "MH-4471", "9,200", "0", "2027-01-12"):
        task = reply(api, value).json()
    assert task["question"]["id"] == "claim"


def test_a_wrong_answer_is_refused_and_the_question_stays(api):
    start(api)
    assert reply(api, "maybe").status_code == 422
    assert api.get("/tasks/1").json()["question"]["id"] == "claim"


def test_a_late_second_click_does_not_answer_the_next_question(api, sarvam):
    upload_and_read(api, "motor_old.pdf")
    sarvam.confidence = 0.79
    start(api, old=None)
    assert reply(api, "Suraksha", "2:insurer").status_code == 200
    assert reply(api, "Suraksha", "2:insurer").status_code == 409


def test_it_asks_for_last_years_paper_when_there_is_none(api):
    assert start(api, old=None).json()["question"]["id"] == "old_paper"
    for wrong in ("1", "99", "the motor one"):  # itself, missing, not a number
        assert reply(api, wrong).status_code == 422

    home = upload(api, name="home_old.pdf").json()["id"]
    assert "two different policies" in reply(api, str(home)).json()["question"]["text"]
    motor = upload(api, name="motor_old.pdf").json()["id"]  # the agent reads it by itself
    task = reply(api, str(motor)).json()
    assert (task["old_document_id"], task["question"]["id"]) == (motor, "claim")


def test_it_asks_which_paper_when_there_are_many(api):
    upload_and_read(api, "motor_old.pdf")
    question = start(api).json()["question"]
    assert question["options"] == ["1", "2"]
    assert "1 (motor_old.pdf), 2 (motor_old.pdf)" in question["text"]
    assert reply(api, "2").json()["old_document_id"] == 2


def test_a_trick_paper_that_you_choose_is_blocked_too(api):
    start(api, old=None)
    trick = upload(api, name="motor_trick.pdf").json()["id"]
    assert reply(api, str(trick)).json()["status"] == "blocked"
