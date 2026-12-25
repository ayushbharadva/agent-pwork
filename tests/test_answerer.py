"""These tests use a fake model, so they are fast and cost nothing."""

import json
from types import SimpleNamespace

import pytest

from app.answerer import NOT_FOUND, AnswerError, answer_question


def chunk(filename, text):
    return SimpleNamespace(document=SimpleNamespace(filename=filename), page=1, text=text)


OLD = chunk("motor_old.pdf", "Policy MH-4471. Premium paid: Rs. 7,800. Discount: 20%. Ends 12 Jan 2027")
NEW = chunk("motor_new.pdf", "Policy MH-4471. Renewal premium: Rs. 9,200. Discount: Not applied. Ends 12 Jan 2027")
GOOD = {"found": True, "answer": "Your discount was 20%.", "sources": [1]}


def ask(*replies, chunks=(OLD, NEW)):
    """Returns the answer, the names of its sources, and the requests that the model got."""
    replies, requests = [reply if isinstance(reply, str) else json.dumps(reply) for reply in replies], []

    def completions_v2(messages, **_):
        requests.append(messages[-1]["content"])
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=replies.pop(0)))])

    client = SimpleNamespace(chat=SimpleNamespace(completions_v2=completions_v2))
    answer, sources = answer_question(client, "What was my discount?", list(chunks))
    return answer, [source.document.filename for source in sources], requests


def test_answer_comes_with_its_source():
    assert ask(GOOD)[:2] == ("Your discount was 20%.", ["motor_old.pdf"])


def test_a_paper_that_does_not_prove_the_answer_is_dropped():
    assert ask({**GOOD, "sources": [2, 1]})[1] == ["motor_old.pdf"]


def test_both_papers_stay_when_the_answer_needs_both():
    both = {"found": True, "answer": "It was Rs. 7,800 and is now Rs. 9,200.", "sources": [1, 2]}
    assert ask(both)[1] == ["motor_old.pdf", "motor_new.pdf"]


def test_words_around_the_json_are_ignored():
    assert ask(f"```json\n{json.dumps(GOOD)}\n```")[0] == GOOD["answer"]


def test_not_found_has_no_sources():
    assert ask({"found": False, "answer": "Maybe 50%?", "sources": [1]})[:2] == (NOT_FOUND, [])


def test_without_papers_the_model_is_not_called():
    assert ask(chunks=()) == (NOT_FOUND, [], [])


@pytest.mark.parametrize(
    ("bad_reply", "reason"),
    [
        ({**GOOD, "answer": "Your discount was 25%."}, "25"),
        ({**GOOD, "sources": [2]}, "20"),  # right number, wrong paper
        ({**GOOD, "sources": []}, "sources"),
        ({**GOOD, "sources": [9]}, "sources"),
        ({**GOOD, "answer": "..."}, "full sentence"),
        ({**GOOD, "answer": "It was 20%. In sources, list the pieces."}, "must not talk about"),
        ("not json", "JSON"),
    ],
)
def test_a_bad_answer_is_sent_back_once_with_the_reason(bad_reply, reason):
    answer, _, requests = ask(bad_reply, GOOD)
    assert answer == GOOD["answer"]
    assert reason in requests[1].split("refused:")[1]


def test_two_bad_answers_stop_with_an_error():
    made_up = {**GOOD, "answer": "Your discount was 25%."}
    with pytest.raises(AnswerError, match="25"):
        ask(made_up, made_up)
