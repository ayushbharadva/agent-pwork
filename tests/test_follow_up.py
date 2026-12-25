"""After sending: wait, look for a reply, and write a reminder that needs your approval."""

import pytest
from sqlalchemy import func, select, update

from app.agent import Tools, build
from app.jobs import due, work
from app.mailbox import MailError
from app.models import Approval, FollowUp
from tests.fakes import fake_embed
from tests.test_agent import change, decide, drafted, reply  # noqa: F401 (drafted is a fixture)

ANSWER = {"sender": "help@insurer.example", "subject": "Re: Policy", "text": "We added your discount again."}


@pytest.fixture
def sent(drafted):  # noqa: F811
    decide(drafted, "approved")
    return drafted


@pytest.fixture
def three_days_later(sessions, saver, sarvam, call):
    """Move the saved time to the past, and do what the timer does."""

    def jump():
        with sessions() as db:
            db.execute(update(FollowUp).where(~FollowUp.done).values(run_at=func.now()))
            db.commit()
            tasks = db.scalars(due().with_only_columns(Approval.task_id)).all()
        for task_id in tasks:
            work(task_id, build(saver), Tools(sarvam, fake_embed, sessions, call))
        return tasks

    return jump


def test_it_waits_three_days(sent, sessions):
    task = sent.get("/tasks/1").json()
    assert task["status"] == "waiting_for_reply"
    with sessions() as db:
        assert db.scalars(due()).all() == []  # not yet
        run_at = db.scalar(select(FollowUp.run_at))
        assert (run_at - db.scalar(select(func.now()))).total_seconds() == pytest.approx(3 * 24 * 3600, abs=60)


def test_no_reply_gives_a_reminder_that_waits_for_you(sent, mailbox, sarvam, three_days_later):
    first = sent.get("/tasks/1").json()["draft"]
    written = sarvam.texts_written
    assert three_days_later() == [1]
    task = sent.get("/tasks/1").json()
    assert (task["status"], task["draft_version"]) == ("waiting_for_approval", 2)
    assert (task["draft"]["to"], task["draft"]["subject"]) == (first["to"], f"Reminder: {first['subject']}")
    assert "MH-4471. I have not received a reply yet" in task["draft"]["body"]
    assert task["draft"]["body"].endswith(first["body"])
    assert (len(mailbox.sent), sarvam.texts_written) == (1, written)  # nothing sent, no AI paid


def test_an_approved_reminder_is_sent_and_it_waits_again(sent, mailbox, three_days_later):
    three_days_later()
    assert decide(sent, "approved", version=1).status_code == 409  # the old approval does not count
    assert decide(sent, "approved", version=2).json()["status"] == "waiting_for_reply"
    three_days_later()
    body = sent.get("/tasks/1").json()["draft"]["body"]
    assert body.count("--- My email of") == 1  # the second reminder repeats the first email, not the reminder
    assert len(mailbox.sent) == 2
    assert mailbox.sent[0]["Message-ID"] != mailbox.sent[1]["Message-ID"]


def test_a_reply_ends_the_task(sent, mailbox, three_days_later):
    mailbox.answers = {mailbox.sent[0]["Message-ID"]: ANSWER}
    three_days_later()
    task = sent.get("/tasks/1").json()
    assert (task["status"], task["reply"]) == ("replied", ANSWER)
    assert three_days_later() == []


def test_a_rejected_reminder_ends_the_task(sent, mailbox, three_days_later):
    three_days_later()
    task = decide(sent, "rejected", version=2).json()
    assert (task["status"], len(mailbox.sent)) == ("closed", 1)


def test_two_timers_at_the_same_time_write_one_reminder(sent, sessions, saver, sarvam, call, three_days_later):
    three_days_later()
    work(1, build(saver), Tools(sarvam, fake_embed, sessions, call))  # a second job for the same reminder
    assert sent.get("/tasks/1").json()["draft_version"] == 2


def test_when_the_inbox_is_down_the_timer_tries_again(sent, mailbox, monkeypatch, three_days_later):
    def broken(_):
        raise MailError("The inbox does not answer.")

    with monkeypatch.context() as down:
        down.setattr(mailbox, "replies", broken)
        three_days_later()
    assert sent.get("/tasks/1").json()["status"] == "failed"
    assert three_days_later() == [1]
    assert sent.get("/tasks/1").json()["status"] == "waiting_for_approval"


def test_after_sending_the_facts_and_the_email_are_fixed(sent, three_days_later):
    assert sent.post("/tasks/1/redo").status_code == 409
    assert change(sent, "New text").status_code == 409
    assert reply(sent, "yes", "reply").status_code == 409
    three_days_later()
    assert sent.post("/tasks/1/redo").status_code == 409
