"""These tests use a fake model, so they are fast and cost nothing."""

import json
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.comparer import Changes
from app.drafter import DraftError, draft_email
from app.llm import numbers_in

CHANGES = Changes(
    insurer="Suraksha Motor Insurance",
    policy_number="MH-4471",
    old_premium=Decimal(7800),
    new_premium=Decimal(9200),
    old_discount=Decimal(20),
    new_discount=Decimal(0),
)
GOOD = {"subject": "Policy MH-4471", "body": "For MH-4471, my premium rose from ₹7,800 to ₹9,200 and my discount is missing. Why?"}
WRONG_NUMBER = {**GOOD, "body": "My premium rose by ₹1,500. Please explain why."}
BLANK = {**GOOD, "body": "Please explain the change. Thanks, [Your Name]"}


class FakeChat:
    def __init__(self, *replies):
        self.replies = [reply if isinstance(reply, str) else json.dumps(reply) for reply in replies]
        self.requests = []

    def completions_v2(self, messages, **options):
        self.requests.append(list(messages))
        message = SimpleNamespace(content=self.replies.pop(0))
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def draft(*replies, name=None):
    chat = FakeChat(*replies)
    return chat, lambda: draft_email(SimpleNamespace(chat=chat), CHANGES, name)


def test_good_draft_gets_a_greeting_and_a_name():
    _, run = draft(GOOD, name="R. Mehta")
    email = run()
    assert email.body.startswith("Dear Suraksha Motor Insurance team,")
    assert email.body.endswith("Regards,\nR. Mehta")


def test_a_second_greeting_is_removed():
    chat, run = draft({**GOOD, "body": "Dear Sir/Madam, for" + GOOD["body"][3:]})
    assert run().body.startswith("Dear Suraksha Motor Insurance team,\n\nFor MH-4471, my premium")
    assert len(chat.requests) == 1


def test_without_a_name_there_is_still_no_blank():
    _, run = draft(GOOD)
    assert run().body.endswith("Regards,\nPolicy holder, MH-4471")


@pytest.mark.parametrize(
    ("bad_reply", "reason"),
    [
        (WRONG_NUMBER, "1500"),
        (BLANK, "blank"),
        ({**GOOD, "body": "Dear Sir please explain the change."}, "greeting"),
        ({**GOOD, "body": "Please explain the change. Kind regards"}, "sign-off"),
        ({**GOOD, "body": GOOD["body"] + " Best,"}, "sign-off"),  # happened in testing
        ({**GOOD, "body": "I made no claim. Please explain the change."}, "claim"),
        ({**GOOD, "body": GOOD["body"].replace("from ₹7,800 to ₹9,200", "from ₹9,200 to ₹7,800")}, "wrong way around"),
        ({**GOOD, "body": "Dear Sir/Madam,"}, "must mention MH-4471"),  # happened in testing
        ({**GOOD, "body": "Policy MH-4471 went from ₹7,800 to ₹9,200. Why?"}, "must mention discount"),
        ({**GOOD, "body": "Policy MH-4471 is now ₹9,200, with no discount. Why?"}, "must mention ₹7,800"),
        ("not json", "JSON"),
        ("", "JSON"),
    ],
)
def test_a_bad_draft_is_sent_back_once_with_the_reason(bad_reply, reason):
    chat, run = draft(bad_reply, GOOD)
    assert "₹7,800" in run().body
    assert len(chat.requests) == 2
    assert reason in chat.requests[1][-1]["content"]


def test_a_discount_that_did_not_change_must_not_be_mentioned():
    same_discount = CHANGES.model_copy(update={"new_discount": Decimal(20)})
    no_discount = {**GOOD, "body": "For MH-4471, my premium rose from ₹7,800 to ₹9,200. Why?"}
    chat = FakeChat(GOOD, no_discount)
    draft_email(SimpleNamespace(chat=chat), same_discount)
    assert "discount" in chat.requests[1][-1]["content"]
    assert "discount" not in chat.requests[0][-1]["content"].lower()


def test_amounts_can_be_named_in_any_order():
    body = "For MH-4471, my premium rose to ₹9,200 from ₹7,800, a lot compared to ₹7,800. My discount is missing. Why?"
    chat, run = draft({**GOOD, "body": body})
    assert body in run().body
    assert len(chat.requests) == 1


def test_three_bad_drafts_stop_with_an_error():
    _, run = draft(WRONG_NUMBER, WRONG_NUMBER, WRONG_NUMBER)
    with pytest.raises(DraftError, match="1500"):
        run()


def test_numbers_in():
    assert numbers_in("₹9,200 (17.9%), policy MH-4471.") == {"9200", "17.9", "4471"}
