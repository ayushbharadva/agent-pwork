"""The result in your language: the right numbers, and paid for only once."""

import pytest

from app import config
from app.speaker import LANGUAGES, for_the_voice, numbers
from tests.test_agent import decide, drafted, reply, start  # noqa: F401 (drafted is a fixture)

HINDI = "/tasks/1/explain/hi-IN"


def test_you_get_the_changes_and_what_to_do_next(drafted):
    text = drafted.get(HINDI).json()["text"]
    assert text.startswith("[hi-IN] The premium went up by ₹1,400. It was ₹7,800, and now it is ₹9,200.")
    assert "The discount is missing. It was 20%" in text and "not send it without your approval" in text
    assert "17.9%" not in text  # read aloud, "₹1,400 (17.9%)" sounds like one number
    assert text.count("[hi-IN]") == 3  # each sentence is translated alone, so facts cannot mix


def test_every_language_works_and_english_needs_no_translation(drafted, sarvam):
    assert len(LANGUAGES) == 11
    for language in LANGUAGES:
        assert drafted.get(f"/tasks/1/explain/{language}").json()["language"] == language
    assert "en-IN" not in [language for language, _ in sarvam.translated]


def test_we_pay_once_for_the_text_and_once_for_the_voice(drafted, sarvam):
    for _ in range(3):
        drafted.get(HINDI)
        assert drafted.get(f"{HINDI}/audio").content.startswith(b"mp3 of [hi-IN]")
    assert (len(sarvam.translated), sarvam.voices_made) == (3, 1)  # 3 sentences


def test_after_your_decision_the_text_is_new(drafted, sarvam):
    drafted.get(HINDI)
    decide(drafted, "approved")
    assert "was sent" in drafted.get(HINDI).json()["text"]
    assert len(sarvam.translated) == 6


def test_a_wrong_number_is_never_shown(drafted, sarvam):
    sarvam.wrong_numbers_from = ("sarvam-translate:v1",)
    assert "₹1,400" in drafted.get(HINDI).json()["text"]  # the spare model did it right
    sarvam.wrong_numbers_from = ("sarvam-translate:v1", "mayura:v1")
    assert drafted.get("/tasks/1/explain/ta-IN").status_code == 502


def test_the_same_number_can_be_written_in_different_ways():
    assert numbers("₹1,25,000 and 17.9%") == numbers("१७.९% १२५०००")
    assert numbers("7,800 to 9,200") != numbers("7,800 to 9,300")


def test_the_voice_gets_a_space_after_a_number():
    assert for_the_voice("₹1,400નો વધારો, 17.9%, MH-4471") == "₹1,400 નો વધારો, 17.9%, MH-4471"


@pytest.mark.parametrize(("asked", "status", "body"), [("bytes=0-1", 206, b"mp"), ("bytes=0-", 206, None), ("bytes=9999-", 200, None)])
def test_an_iphone_can_ask_for_a_part_of_the_voice(drafted, asked, status, body):
    whole = drafted.get(f"{HINDI}/audio").content
    part = drafted.get(f"{HINDI}/audio", headers={"Range": asked})
    assert (part.status_code, part.content) == (status, body or whole)
    if status == 206:
        assert part.headers["content-range"] == f"bytes 0-{len(part.content) - 1}/{len(whole)}"


def test_only_your_own_tasks_and_only_known_languages(drafted, api):
    assert drafted.get("/tasks/1/explain/fr-FR").status_code == 404
    api.cookies.clear()
    api.post("/register", json={"email": "new@example.com", "password": "a long password"})
    assert api.get(HINDI).status_code == 404
    assert api.get(f"{HINDI}/audio").status_code == 404


def test_only_something_new_counts_for_the_daily_limit(drafted, monkeypatch):
    monkeypatch.setitem(config.LIMITS, "request", (2, 100, 100))
    for _ in range(3):
        assert drafted.get(f"{HINDI}/audio").status_code == 200  # one text and one voice
    assert drafted.get("/tasks/1/explain/ta-IN").status_code == 429


def test_nothing_to_explain_before_the_papers_are_compared(api):
    start(api, old=None)
    assert api.get(HINDI).status_code == 404
