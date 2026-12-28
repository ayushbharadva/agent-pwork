"""On the public server, the made-up papers cost almost nothing and work even when the money is gone."""

import pytest
from sqlalchemy import func, select, text, update

from app import config, limits
from app.models import Use
from tests.fakes import SAMPLES, upload
from tests.test_agent import decide, start

HINDI = "/tasks/1/explain/hi-IN"


@pytest.fixture
def public(api, monkeypatch):
    monkeypatch.setattr(config, "FREE_SAMPLES", True)
    monkeypatch.setattr(config, "LIMITS", {"paper": (6, 7, 9), "request": (30, 40, 50), "sample": (40, 60, 90)})
    monkeypatch.setattr(config, "BUDGET_A_DAY", 10)
    monkeypatch.setattr(config, "BUDGET", 20)
    return api


def run_the_samples(api) -> dict:
    """What a visitor does with the two buttons."""
    task = start(api, old=None).json()
    while question := task["question"]:
        if question["field"]:
            answer = "0"  # the discount in the new letter: Sarvam was not sure about it
        else:
            answer = "no" if question["id"] == "claim" else str(upload(api).json()["id"])
        task = api.post(f"/tasks/{task['id']}/answer", json={"question_id": question["id"], "answer": answer}).json()
    return task


def spend_all(sessions, rupees):
    with sessions() as db:
        db.add(Use(user_id=2, kind="money", rupees=rupees))
        db.commit()


def spent(sessions):
    with sessions() as db:
        return db.scalar(select(func.sum(Use.rupees)))


def test_a_sample_is_never_read_again_but_the_email_is_new(public, sarvam, sessions):
    task = run_the_samples(public)
    assert task["status"] == "waiting_for_approval"
    assert [change["field"] for change in task["changes"]] == ["premium", "discount_percent"]
    assert (sarvam.papers_read, sarvam.texts_read, sarvam.texts_checked) == (0, 0, 0)
    assert sarvam.texts_written == 1
    assert spent(sessions) < 0.3


def test_samples_still_work_when_somebody_used_up_the_budget(public, sessions):
    spend_all(sessions, 8)  # 80 % of the day
    refused = upload(public, name="home_old.pdf")
    assert (refused.status_code, "made-up papers" in refused.json()["detail"]) == (429, True)
    assert run_the_samples(public)["status"] == "waiting_for_approval"


def test_the_total_budget_also_stops_the_samples(public, sessions):
    spend_all(sessions, 20)
    paper = upload(public, name="motor_new.pdf").json()["id"]  # free
    assert public.post("/tasks", json={"document_id": paper}).status_code == 429


def test_the_day_starts_again_but_the_total_does_not(public, sessions):
    def upload_after(rupees):
        spend_all(sessions, rupees)
        with sessions() as db:
            db.execute(update(Use).values(at=func.now() - text("interval '25 hours'")))
            db.commit()
        return upload(public, name="home_old.pdf").status_code

    assert [upload_after(8), upload_after(8)] == [201, 429]


def test_the_second_visitor_gets_the_same_translation_and_voice(public, sarvam):
    run_the_samples(public)
    first = public.get(HINDI).json()["text"], public.get(f"{HINDI}/audio").content
    bought = len(sarvam.translated), sarvam.voices_made
    public.post("/register", json={"email": "new@example.com", "password": "a long password"})
    second = f"/tasks/{run_the_samples(public)['id']}/explain/hi-IN"
    assert (public.get(second).json()["text"], public.get(f"{second}/audio").content) == first
    assert (len(sarvam.translated), sarvam.voices_made) == bought


def test_a_voice_that_came_later_is_shared_too(public, sarvam):
    run_the_samples(public)
    public.get(HINDI)
    other = f"/tasks/{run_the_samples(public)['id']}/explain/hi-IN"
    public.get(other)
    public.get(f"{HINDI}/audio")
    assert public.get(f"{other}/audio").status_code == 200
    assert sarvam.voices_made == 1


def test_a_real_paper_never_shares_its_result(public, sarvam, monkeypatch):
    """Not even when the words are the same."""
    monkeypatch.setattr(config, "FREE_SAMPLES", False)
    monkeypatch.setattr(config, "BUDGET_A_DAY", 0)
    task = run_the_samples(public)
    public.get(HINDI)
    public.post("/register", json={"email": "new@example.com", "password": "a long password"})
    other = run_the_samples(public)
    public.get(f"/tasks/{other['id']}/explain/hi-IN")
    assert (task["id"], other["id"], len(sarvam.translated)) == (1, 2, 6)


def test_a_file_with_the_name_of_a_sample_is_not_a_sample(public, sarvam):
    fake = upload(public, (SAMPLES / "motor_trick.pdf").read_bytes(), "motor_new.pdf").json()["id"]
    assert public.post("/tasks", json={"document_id": fake}).json()["status"] == "blocked"
    assert sarvam.papers_read == 1


def test_many_accounts_on_one_connection_are_stopped_together(public):
    def papers_of_a_new_account(number, address):
        public.post("/register", json={"email": f"a{number}@example.com", "password": "a long password"})
        public.headers["X-Visitor"] = address
        return [upload(public, name="home_old.pdf").status_code for _ in range(4)]

    assert papers_of_a_new_account(1, "10.0.0.1") == [201] * 4
    assert papers_of_a_new_account(2, "10.0.0.1") == [201] * 3 + [429]
    assert "internet connection" in upload(public, name="home_old.pdf").json()["detail"]
    assert papers_of_a_new_account(3, "10.0.0.2")[:2] == [201] * 2


def test_we_forget_the_address_after_a_day(public, sessions):
    public.headers["X-Visitor"] = "10.0.0.1"
    upload(public)
    with sessions() as db:
        db.execute(update(Use).values(at=func.now() - text("interval '25 hours'")))
        db.commit()
    public.headers["X-Visitor"] = "10.0.0.2"
    upload(public)
    with sessions() as db:
        assert db.scalars(select(Use.connection).order_by(Use.id)).all() == [None, "10.0.0.2"]


def test_one_home_is_one_connection():
    same = {limits.connection_of(address) for address in ("2001:db8:1:2::5", "2001:db8:1:2:ffff::9")}
    assert same == {"2001:db8:1:2::/64"}
    assert limits.connection_of("152.59.52.1") == "152.59.52.1"
    assert limits.connection_of("nonsense") is limits.connection_of(None) is None


def test_the_email_of_a_sample_can_be_sent(public, mailbox):
    run_the_samples(public)
    assert decide(public, "approved").json()["status"] == "waiting_for_reply"
    assert len(mailbox.sent) == 1
