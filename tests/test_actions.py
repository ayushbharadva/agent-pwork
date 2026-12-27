"""Sending: only approved emails, to the approved address."""

import os
import signal
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest

from app import tool_client
from app.mailbox import MailError, Reply
from app.tool_client import SERVER, ToolError, call_tool
from tests.conftest import TEST_URL
from tests.test_agent import change, decide, drafted, start, reply  # noqa: F401 (drafted is a fixture)


def test_an_approved_email_is_sent_exactly_as_you_saw_it(drafted, mailbox):
    draft = drafted.get("/tasks/1").json()["draft"]
    assert draft["to"] == "help@insurer.example"
    decide(drafted, "approved")
    (mail,) = mailbox.sent
    assert (mail["To"], mail["Subject"]) == (draft["to"], draft["subject"])
    assert mail.get_content().strip() == draft["body"]


def test_nothing_is_sent_before_or_without_an_approval(drafted, mailbox):
    change(drafted, "New text")
    decide(drafted, "approved", version=1)
    decide(drafted, "rejected", version=2)
    assert mailbox.sent == []


@pytest.mark.parametrize("approval_id", [1, 99])
def test_the_tool_itself_refuses_without_an_approval(drafted, call, mailbox, approval_id):
    decide(drafted, "rejected")
    for tool, more in (("send_email", {}), ("add_reminder", {"minutes": 1})):
        with pytest.raises(ToolError, match="no approval"):
            call(tool, approval_id=approval_id, **more)
    assert mailbox.sent == []


def test_without_a_clear_address_you_must_add_one(api, sarvam, mailbox):
    sarvam.address = "help@insurer.example or sales@insurer.example"
    start(api)
    assert reply(api, "no").json()["draft"]["to"] == ""
    refused = decide(api, "approved")
    assert (refused.status_code, mailbox.sent) == (422, [])
    assert change(api, "Why?", to="help@insurer.example").status_code == 200
    assert decide(api, "approved", version=2).json()["status"] == "waiting_for_reply"


@pytest.mark.parametrize("to", ["", "help", "a@b.example, c@d.example", "a@b.example\nBcc: c@d.example"])
def test_the_address_must_be_one_normal_address(drafted, to):
    assert change(drafted, "Why?", to=to).status_code == 422


def test_a_subject_with_two_lines_cannot_add_hidden_receivers(drafted, mailbox):
    body = {"draft_version": 1, "to": "help@insurer.example", "subject": "Hi\nBcc: x@y.example", "body": "Why?"}
    drafted.put("/tasks/1/draft", json=body)
    decide(drafted, "approved", version=2)
    (mail,) = mailbox.sent
    assert (mail["Bcc"], mail["Subject"]) == (None, "Hi Bcc: x@y.example")


def test_when_the_mail_server_is_down_you_can_try_again(drafted, mailbox, monkeypatch):
    def broken(_):
        raise MailError("The mail server did not take the email.")

    with monkeypatch.context() as down:
        down.setattr(mailbox, "send", broken)
        task = decide(drafted, "approved").json()
    assert (task["status"], task["error"][:15]) == ("failed", "The mail server")
    assert drafted.post("/tasks/1/continue").json()["status"] == "waiting_for_reply"
    assert len(mailbox.sent) == 1


def test_a_crash_right_after_sending_does_not_send_twice(drafted, mailbox):
    mailbox.crash_after_sending = True
    assert decide(drafted, "approved").json()["status"] == "failed"  # sent, but we could not save that it was sent
    assert drafted.post("/tasks/1/continue").json()["status"] == "waiting_for_reply"
    assert len(mailbox.sent) == 1


def test_the_same_tool_call_many_times_sends_one_email(drafted, call, mailbox):
    decide(drafted, "approved")
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda _: call("send_email", approval_id=1), range(4)))
    assert len(mailbox.sent) == 1


def test_the_real_tool_server_starts_and_never_gets_the_sarvam_key(sessions, monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "secret")
    server = SERVER.model_copy(update={"env": {**SERVER.env, "DATABASE_URL": TEST_URL.render_as_string(hide_password=False)}})
    with pytest.raises(ToolError, match="no approval 1"):
        call_tool("send_email", server=server, approval_id=1)
    assert "SARVAM_API_KEY" not in SERVER.env


def running_servers() -> list[int]:
    found = subprocess.run(["pgrep", "-P", str(os.getpid()), "-f", "app.tool_server"], capture_output=True, text=True)
    return [int(pid) for pid in found.stdout.split()]


@pytest.fixture
def kept_server(sessions, monkeypatch):
    """The worker's way: one tool server that keeps running. Here it uses the test database."""
    env = {**SERVER.env, "DATABASE_URL": TEST_URL.render_as_string(hide_password=False)}
    monkeypatch.setattr(tool_client, "SERVER", SERVER.model_copy(update={"env": env}))
    yield
    tool_client.disconnect()
    assert running_servers() == []


def use_a_tool(_=None):
    with pytest.raises(ToolError, match="no approval 1"):
        call_tool("send_email", approval_id=1)


def test_many_calls_share_one_tool_server(kept_server):
    use_a_tool()
    first = running_servers()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(use_a_tool, range(8)))
    assert len(first) == 1
    assert running_servers() == first


def test_a_new_tool_server_starts_when_the_old_one_dies(kept_server):
    use_a_tool()
    (old,) = running_servers()
    os.kill(old, signal.SIGKILL)
    use_a_tool()
    (new,) = running_servers()
    assert new != old


def test_a_reminder_starts_when_the_email_was_sent_and_is_set_once(drafted, call):
    decide(drafted, "approved")  # the agent sets a reminder for 3 days later
    first = call("add_reminder", approval_id=1, minutes=60)
    sent = call("send_email", approval_id=1)  # already sent, so it only tells you when
    assert datetime.fromisoformat(first) - datetime.fromisoformat(sent) == timedelta(days=3)
    assert call("add_reminder", approval_id=1, minutes=5) == first


def test_only_answers_to_our_own_emails_are_read(drafted, call, mailbox):
    decide(drafted, "approved")
    answer = Reply(sender="help@insurer.example", subject="Re", text="We will fix it.")
    mailbox.answers = {mailbox.sent[0]["Message-ID"]: answer, "<other@x.example>": answer}
    assert call("read_replies", task_id=1) == [answer.model_dump()]
    assert call("read_replies", task_id=2) == []
