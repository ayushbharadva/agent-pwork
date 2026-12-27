"""The agent from the first click to the end, with a real database and a fake Sarvam."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from kombu.exceptions import OperationalError

from app.agent import build
from app.main import app, current_user, get_graph, get_queue
from app.models import Approval
from tests.fakes import MOTOR_EMAIL, upload, upload_and_read


def start(api, new="motor_new.pdf", old="motor_old.pdf"):
    if old:
        upload_and_read(api, old)
    document_id = upload(api, name=new).json()["id"]
    return api.post("/tasks", json={"document_id": document_id, "your_name": "R. Mehta"})


def reply(api, answer, question_id=None):
    question_id = question_id or api.get("/tasks/1").json()["question"]["id"]
    return api.post("/tasks/1/answer", json={"question_id": question_id, "answer": answer})


def decide(api, decision, version=1):
    return api.post("/tasks/1/decision", json={"draft_version": version, "decision": decision})


def change(api, body, version=1, to="help@insurer.example"):
    return api.put("/tasks/1/draft", json={"draft_version": version, "to": to, "subject": "My policy", "body": body})


def test_one_run_goes_from_paper_to_draft(api):
    assert start(api).status_code == 201
    task = reply(api, "no").json()
    assert (task["status"], task["new_document_id"], task["old_document_id"]) == ("waiting_for_approval", 2, 1)
    premium, discount = task["changes"]
    assert premium["text"].startswith("Premium went up by ₹1,400")
    assert premium["old"] == {"document_id": 1, "filename": "motor_old.pdf", "page": 1, "value": "₹7,800"}
    assert premium["new"] == {"document_id": 2, "filename": "motor_new.pdf", "page": 1, "value": "₹9,200"}
    assert (discount["old"]["value"], discount["new"]["value"]) == ("20%", "0%")
    assert task["draft"]["body"].endswith("Regards,\nR. Mehta")
    assert api.get("/tasks/1").json() == task


def test_you_can_follow_the_steps_while_the_agent_works(api, sarvam, monkeypatch):
    upload_and_read(api, "motor_old.pdf")
    document_id = upload(api, name="motor_new.pdf").json()["id"]

    seen, check = [], sarvam.create

    def look_while_checking(**request):
        task = api.get("/tasks/1").json()
        seen.append((task["status"], task["step"]))
        return check(**request)

    monkeypatch.setattr(sarvam, "create", look_while_checking)
    api.post("/tasks", json={"document_id": document_id})
    assert seen == [("working", "check_safety")]
    (row,) = api.get("/tasks").json()
    assert (row["filename"], row["status"]) == ("motor_new.pdf", "waiting_for_answer")
    assert (row["insurer"], row["policy_number"]) == ("Suraksha Motor Insurance", "MH-4471")
    assert (row["old_premium"], row["new_premium"]) == ("₹7,800", "₹9,200")


def test_after_an_error_only_the_failed_step_runs_again(api, sarvam, saver, monkeypatch):
    sarvam.reply = {"subject": "", "body": ""}
    start(api)
    failed = reply(api, "no")
    assert failed.json()["status"] == "failed"
    assert "saved" in failed.json()["error"]

    monkeypatch.setitem(app.dependency_overrides, get_graph, lambda: build(saver))  # like a restarted server
    sarvam.reply = MOTOR_EMAIL
    task = api.post("/tasks/1/continue").json()
    assert (task["status"], task["error"]) == ("waiting_for_approval", None)
    assert (sarvam.papers_read, sarvam.texts_read) == (2, 2)  # two papers, each read once


def test_the_api_answers_before_the_work_is_done(api, sarvam, monkeypatch):
    jobs = []
    monkeypatch.setitem(app.dependency_overrides, get_queue, lambda: jobs.append)
    task = start(api, old=None).json()
    assert (task["status"], jobs, sarvam.papers_read) == ("working", [1], 0)


def test_a_dead_queue_does_not_lose_your_answer(api, monkeypatch):
    start(api)

    def no_redis(_):
        raise OperationalError("no connection")

    worker = app.dependency_overrides[get_queue]
    monkeypatch.setitem(app.dependency_overrides, get_queue, lambda: no_redis)
    task = reply(api, "no").json()
    assert task["status"] == "failed"
    assert "Is Redis running?" in task["error"]
    monkeypatch.setitem(app.dependency_overrides, get_queue, worker)
    assert "I did not make a claim" in api.post("/tasks/1/continue").json()["draft"]["body"]


def test_a_job_that_runs_twice_does_the_work_once(api, sarvam):
    start(api)
    run_job = app.dependency_overrides[get_queue]()
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(run_job, [1, 1, 1]))
    run_job(99)  # its task was deleted
    assert (sarvam.papers_read, api.get("/tasks/1").json()["status"]) == (2, "waiting_for_answer")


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
        ids = list(pool.map(lambda _: api.post("/tasks", json={"document_id": document_id}).json()["id"], range(2)))
        clicks = list(pool.map(lambda _: api.post("/tasks/1/continue").json(), range(2)))
    assert ids == [1, 1]
    assert clicks[0] == clicks[1]
    assert (sarvam.papers_read, sarvam.texts_read, sarvam.texts_checked) == (2, 2, 2)


def test_another_user_cannot_see_or_start_my_task(api, monkeypatch):
    start(api)
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: 2)
    assert api.get("/tasks/1").status_code == 404
    assert api.post("/tasks/1/continue").status_code == 404
    assert reply(api, "no", "claim").status_code == 404
    assert decide(api, "approved").status_code == 404
    assert change(api, "New text").status_code == 404
    assert api.post("/tasks/1/redo").status_code == 404
    assert api.post("/tasks", json={"document_id": 2}).status_code == 404
    # The old paper of another person is never used, even with the same policy number.
    assert api.get("/tasks").json() == []
    task = start(api, old=None).json()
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


# Approval


@pytest.fixture
def drafted(api):
    start(api)
    reply(api, "no")
    return api


@pytest.mark.parametrize(("decision", "status"), [("approved", "waiting_for_reply"), ("rejected", "rejected")])
def test_your_decision_is_saved_with_the_exact_text(drafted, sessions, decision, status):
    draft = drafted.get("/tasks/1").json()["draft"]
    assert decide(drafted, decision).json()["status"] == status
    with sessions() as db:
        (row,) = db.query(Approval).all()
        assert (row.task_id, row.draft_version, row.decision) == (1, 1, decision)
        assert {"to": row.recipient, "subject": row.subject, "body": row.body} == draft


def test_nothing_is_approved_until_you_say_so(drafted, sessions):
    assert drafted.post("/tasks/1/continue").json()["status"] == "waiting_for_approval"
    with sessions() as db:
        assert db.query(Approval).count() == 0


def test_a_changed_email_needs_a_new_approval(drafted, sessions):
    task = change(drafted, "Please explain the new premium.").json()
    assert (task["status"], task["draft_version"]) == ("waiting_for_approval", 2)
    assert decide(drafted, "approved", version=1).status_code == 409  # an approval of the old text
    assert decide(drafted, "approved", version=2).json()["status"] == "waiting_for_reply"
    with sessions() as db:
        assert db.query(Approval).one().body == "Please explain the new premium."


def test_after_a_restart_you_can_still_approve(drafted, saver, sarvam, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, get_graph, lambda: build(saver))
    assert decide(drafted, "approved").json()["status"] == "waiting_for_reply"
    assert (sarvam.papers_read, sarvam.texts_written) == (2, 1)  # nothing ran twice


def test_two_approvals_at_the_same_time_count_once(drafted, sessions):
    with ThreadPoolExecutor(2) as pool:
        codes = sorted(pool.map(lambda _: decide(drafted, "approved").status_code, range(2)))
    assert codes == [200, 409]
    with sessions() as db:
        assert db.query(Approval).count() == 1


def test_a_finished_task_cannot_change(drafted):
    decide(drafted, "rejected")
    assert decide(drafted, "approved").status_code == 409
    assert change(drafted, "New text").status_code == 409
    assert drafted.post("/tasks/1/continue").json()["status"] == "rejected"


def test_an_answer_cannot_approve_an_email(drafted):
    assert reply(drafted, "approved", "approval").status_code == 409


def test_an_empty_email_is_refused(drafted):
    assert change(drafted, "  ").status_code == 422


# Corrections


def test_you_can_confirm_all_unsure_fields_at_once(api, sarvam):
    upload_and_read(api, "motor_old.pdf")
    sarvam.confidence = 0.79
    question = start(api, old=None).json()["question"]
    assert (question["document_id"], question["field"]) == (2, "insurer")
    fields = api.get("/documents/2").json()["fields"]
    api.patch("/documents/2/fields", json={field["name"]: field["value"] for field in fields})
    assert api.post("/tasks/1/redo").json()["question"]["id"] == "claim"


def test_a_correction_after_the_email_writes_a_new_email(drafted, sarvam):
    drafted.patch("/documents/2/fields", json={"premium": "8000", "discount_percent": "20"})
    sarvam.reply = {"subject": "MH-4471", "body": "MH-4471 went from ₹7,800 to ₹8,000. Why?"}
    task = drafted.post("/tasks/1/redo").json()
    assert (task["status"], task["draft_version"]) == ("waiting_for_approval", 2)
    assert "₹8,000" in task["draft"]["body"]
    assert "claim" not in task["draft"]["body"]  # the discount is fine now
    assert decide(drafted, "approved", version=1).status_code == 409
    assert sarvam.papers_read == 2  # nothing was read or paid for again


def test_a_correction_can_show_that_nothing_got_worse(drafted):
    drafted.patch("/documents/2/fields", json={"premium": "7800", "discount_percent": "20"})
    task = drafted.post("/tasks/1/redo").json()
    assert (task["status"], task["draft"]) == ("nothing_to_do", None)


def test_old_changes_disappear_when_the_old_paper_no_longer_fits(drafted):
    drafted.patch("/documents/2/fields", json={"policy_number": "ZZ-1"})
    task = drafted.post("/tasks/1/redo").json()
    assert (task["question"]["id"], task["changes"], task["draft"]) == ("old_paper", [], None)


def test_a_decided_task_cannot_start_again(drafted):
    decide(drafted, "approved")
    assert drafted.post("/tasks/1/redo").status_code == 409
