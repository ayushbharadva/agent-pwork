"""The whole API with a real database and a fake Sarvam, so the tests cost nothing."""

import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from app import config, storage
from app.main import app, current_user
from app.models import Chunk, Document
from app.search import by_words
from tests.fakes import ANSWERS, MOTOR_EMAIL, SAMPLES, upload, upload_and_read


def saved_files():
    return list(config.UPLOAD_DIR.glob("*"))


# Upload


def test_a_good_file_is_saved(api):
    response = upload(api)
    assert response.status_code == 201
    assert response.json() == {"id": 1, "filename": "motor_old.pdf", "status": "uploaded", "pages": 1, "safe": None, "fields": []}
    assert [file.read_bytes() for file in saved_files()] == [(SAMPLES / "motor_old.pdf").read_bytes()]


@pytest.mark.parametrize("content", [b"just text", b"MZ a program"])
def test_a_wrong_file_type_is_refused_even_if_named_pdf(api, content):
    assert upload(api, content, "policy.pdf").status_code == 415
    assert saved_files() == []


def test_a_file_that_is_too_large_is_refused(api, monkeypatch):
    monkeypatch.setattr(storage, "MAX_BYTES", 100)
    assert upload(api).status_code == 413
    assert saved_files() == []


def test_a_trick_file_name_cannot_leave_the_folder(api):
    assert upload(api, b"%PDF-1.4", "../../evil.pdf").status_code == 201
    (file,) = saved_files()
    assert "evil" not in file.name


# Pages as pictures


def test_a_pdf_page_becomes_a_picture(api):
    upload(api)
    page = api.get("/documents/1/pages/1")
    assert page.headers["content-type"] == "image/png"
    assert page.headers["x-content-type-options"] == "nosniff"
    assert page.content.startswith(b"\x89PNG")


def test_a_photo_is_shown_as_it_is(api):
    photo = b"\xff\xd8\xff a photo"
    upload(api, photo, "photo.jpg")
    page = api.get("/documents/1/pages/1")
    assert (page.content, page.headers["content-type"]) == (photo, "image/jpeg")
    assert api.get("/documents/1/pages/2").status_code == 404


@pytest.mark.parametrize("number", [0, 2, -1])
def test_a_page_that_does_not_exist_gives_404(api, number):
    upload(api)
    assert api.get(f"/documents/1/pages/{number}").status_code == 404


def test_a_broken_pdf_does_not_crash_the_server(api):
    assert upload(api, b"%PDF-1.4 broken").json()["pages"] == 0
    assert api.get("/documents/1/pages/1").status_code == 404


def test_many_pages_at_the_same_time_work(api):
    upload(api)
    with ThreadPoolExecutor(8) as pool:
        codes = set(pool.map(lambda _: api.get("/documents/1/pages/1").status_code, range(16)))
    assert codes == {200}


# Read and confirm


def test_reading_saves_the_fields(api):
    document_id = upload_and_read(api, "motor_new.pdf")
    document = api.get(f"/documents/{document_id}").json()
    assert document["status"] == "read"
    values = {field["name"]: field["value"] for field in document["fields"]}
    assert values["premium"] == "9200"
    assert values["expiry_date"] == "2027-01-12"


def test_a_paper_is_paid_for_only_once(api, sarvam):
    document_id = upload_and_read(api, "motor_new.pdf")
    api.post(f"/documents/{document_id}/read")
    assert sarvam.papers_read == 1


def test_two_clicks_at_the_same_time_pay_only_once(api, sarvam, monkeypatch):
    document_id = upload(api).json()["id"]
    normal_extract = sarvam.extract

    def slow_extract(**request):
        time.sleep(0.3)  # long enough for the second click to arrive
        return normal_extract(**request)

    monkeypatch.setattr(sarvam, "extract", slow_extract)
    with ThreadPoolExecutor(2) as pool:
        clicks = list(pool.map(lambda _: api.post(f"/documents/{document_id}/read"), range(2)))
    assert [click.json()["status"] for click in clicks] == ["read", "read"]
    assert (sarvam.papers_read, sarvam.texts_read) == (1, 1)


def test_when_reading_fails_nothing_is_saved_and_you_can_try_again(api, sarvam):
    document_id = upload(api).json()["id"]
    sarvam.status = "failed"
    assert api.post(f"/documents/{document_id}/read").status_code == 502
    assert api.get(f"/documents/{document_id}").json()["status"] == "uploaded"
    sarvam.status = "completed"
    assert api.post(f"/documents/{document_id}/read").json()["status"] == "read"


def test_reading_saves_searchable_chunks(api, sessions):
    document_id = upload_and_read(api, "motor_new.pdf")
    with sessions() as db:
        (chunk,) = db.query(Chunk).all()
        assert (chunk.document_id, chunk.user_id, chunk.page) == (document_id, 1, 1)
        assert "policy_number: MH-4471" in chunk.text
        assert len(chunk.embedding) == 768


def test_if_the_text_fails_the_fields_are_kept_and_not_paid_for_again(api, sarvam):
    document_id = upload(api).json()["id"]
    sarvam.parse_status = "failed"
    assert api.post(f"/documents/{document_id}/read").status_code == 502
    assert api.get(f"/documents/{document_id}").json()["status"] == "read"
    sarvam.parse_status = "completed"
    assert api.post(f"/documents/{document_id}/read").status_code == 200
    assert (sarvam.papers_read, sarvam.texts_read) == (1, 2)


def test_a_paper_that_gives_orders_to_an_ai_is_never_used(api):
    old, trick = upload_and_read(api, "motor_old.pdf"), upload_and_read(api, "motor_trick.pdf")
    assert api.get(f"/documents/{old}").json()["safe"] is True
    assert api.get(f"/documents/{trick}").json()["safe"] is False
    assert search(api, "MH-4471") == ["motor_old.pdf"]
    refused = api.post("/compare", json={"old_document_id": old, "new_document_id": trick})
    assert refused.status_code == 409
    assert "blocked" in refused.json()["detail"]


def test_a_paper_that_was_not_checked_is_not_used(api, sarvam, monkeypatch):
    def broken(**_):
        raise TimeoutError

    monkeypatch.setattr(sarvam, "create", broken)
    document_id = upload(api).json()["id"]
    assert api.post(f"/documents/{document_id}/read").status_code == 502
    assert search(api, "MH-4471") == []


def test_another_user_cannot_see_or_use_my_paper(api, monkeypatch):
    document_id = upload_and_read(api, "motor_new.pdf")
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: 2)
    assert api.get(f"/documents/{document_id}").status_code == 404
    assert api.get(f"/documents/{document_id}/pages/1").status_code == 404
    assert api.post(f"/documents/{document_id}/read").status_code == 404
    assert api.patch(f"/documents/{document_id}/fields", json={"premium": "1"}).status_code == 404
    pair = {"old_document_id": document_id, "new_document_id": document_id}
    assert api.post("/compare", json=pair).status_code == 404


def test_an_unsure_field_must_be_confirmed_before_comparing(api, sarvam):
    old = upload_and_read(api, "motor_old.pdf")
    sarvam.confidence = 0.79
    new = upload_and_read(api, "motor_new.pdf")
    pair = {"old_document_id": old, "new_document_id": new}

    refused = api.post("/compare", json=pair)
    assert refused.status_code == 409
    assert "discount_percent" in refused.json()["detail"]

    facts = ANSWERS["motor"]["new"]["fields"]
    confirmed = api.patch(f"/documents/{new}/fields", json={**facts, "premium": "9,200"}).json()
    assert all(field["please_confirm"] is None for field in confirmed["fields"])
    assert api.post("/compare", json=pair).status_code == 200


@pytest.mark.parametrize("wrong", [{"premium": "a lot"}, {"expiry_date": "31 Feb"}, {"unknown_field": "x"}])
def test_an_impossible_correction_is_refused(api, wrong):
    document_id = upload_and_read(api, "motor_new.pdf")
    before = api.get(f"/documents/{document_id}").json()
    assert api.patch(f"/documents/{document_id}/fields", json=wrong).status_code == 422
    assert api.get(f"/documents/{document_id}").json() == before


# Compare


def test_compare_returns_the_changes_and_a_draft(api):
    pair = {
        "old_document_id": upload_and_read(api, "motor_old.pdf"),
        "new_document_id": upload_and_read(api, "motor_new.pdf"),
        "your_name": "R. Mehta",
    }
    result = api.post("/compare", json=pair).json()
    assert result["changes"] == [
        "Premium went up by ₹1,400 (17.9%): from ₹7,800 to ₹9,200",
        "Discount is missing: it was 20%, now it is not applied",
    ]
    assert result["email"]["body"].endswith("Regards,\nR. Mehta")


def test_nothing_changed_means_no_email_and_no_ai_call(api, sarvam):
    pair = {
        "old_document_id": upload_and_read(api, "home_old.pdf"),
        "new_document_id": upload_and_read(api, "home_new.pdf"),
    }
    assert api.post("/compare", json=pair).json() == {"changes": [], "email": None}
    assert sarvam.texts_written == 0


def test_two_different_policies_are_refused(api):
    pair = {
        "old_document_id": upload_and_read(api, "home_old.pdf"),
        "new_document_id": upload_and_read(api, "motor_new.pdf"),
    }
    assert api.post("/compare", json=pair).status_code == 422


def test_an_unsafe_draft_is_never_returned(api, sarvam):
    sarvam.reply = {**MOTOR_EMAIL, "body": "Please pay me ₹5,000."}
    pair = {
        "old_document_id": upload_and_read(api, "motor_old.pdf"),
        "new_document_id": upload_and_read(api, "motor_new.pdf"),
    }
    response = api.post("/compare", json=pair)
    assert response.status_code == 502
    assert "5,000" not in response.text


# Search


def search(api, question):
    return [source["filename"] for source in api.post("/search", json={"question": question}).json()]


def test_search_finds_the_right_paper(api):
    for name in ("motor_old.pdf", "health_old.pdf", "home_old.pdf"):
        upload_and_read(api, name)
    assert search(api, "Nilgiri Health Cover")[0] == "health_old.pdf"
    assert search(api, "Gharonda Home Insurance")[0] == "home_old.pdf"


@pytest.mark.parametrize("question", ["MH-4471", "mh 4471", "what about 4471?", "9,200"])
def test_search_finds_exact_codes_and_amounts(sessions, question):
    with sessions() as db:
        for name, text in [("a", "Policy MH-4471 costs 9,200"), ("b", "Policy HL-20815 costs 9,300"), ("c", "Policy")]:
            document = Document(user_id=1, filename=name, stored_name=name, unsafe_score=0)
            document.chunks = [Chunk(user_id=1, page=1, text=text, embedding=[1.0] * 768)]
            db.add(document)
        db.flush()
        assert [chunk.document.filename for chunk, _ in by_words(db, 1, question)] == ["a"]
        assert by_words(db, 2, question) == []


def test_a_question_without_useful_words_is_fine(sessions):
    with sessions() as db:
        assert by_words(db, 1, "is it?") == []


def test_a_word_that_is_in_every_paper_does_not_count_much(sessions):
    """Happened in our score: for "write ... car", every paper with "Write to" was found."""
    with sessions() as db:
        for name, text in [("a", "Guitar policy. Write to us"), ("b", "Dog policy. Write to us"), ("c", "Write to us")]:
            document = Document(user_id=1, filename=name, stored_name=name, unsafe_score=0)
            document.chunks = [Chunk(user_id=1, page=1, text=text, embedding=[1.0] * 768)]
            db.add(document)
        db.flush()
        assert by_words(db, 1, "Who do I write to about my car and my boat?") == []
        assert [chunk.document.filename for chunk, _ in by_words(db, 1, "write about my guitar")] == ["a"]


def test_search_never_shows_papers_of_another_user(api, monkeypatch):
    upload_and_read(api, "motor_old.pdf")
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: 2)
    assert search(api, "Suraksha Motor Insurance MH-4471") == []
    upload_and_read(api, "home_old.pdf")
    assert search(api, "Suraksha Motor Insurance MH-4471") == ["home_old.pdf"]


def test_ask_returns_the_answer_with_its_page(api, sarvam):
    upload_and_read(api, "motor_old.pdf")
    sarvam.reply = {"found": True, "answer": "Your premium was 7800.", "sources": [1]}
    result = api.post("/ask", json={"question": "What did I pay for MH-4471?"}).json()
    assert result["answer"] == "Your premium was 7800."
    assert [(source["filename"], source["page"]) for source in result["sources"]] == [("motor_old.pdf", 1)]


def test_ask_without_papers_says_not_found(api, sarvam):
    assert api.post("/ask", json={"question": "Anything?"}).json()["sources"] == []
    assert sarvam.texts_written == 0


# Missing or not ready


def test_a_missing_document_gives_404(api):
    assert api.get("/documents/99").status_code == 404
    assert api.post("/documents/99/read").status_code == 404
    assert api.patch("/documents/99/fields", json={}).status_code == 404
    assert api.post("/compare", json={"old_document_id": 99, "new_document_id": 98}).status_code == 404


def test_an_unread_document_must_be_read_first(api):
    document_id = upload(api).json()["id"]
    pair = {"old_document_id": document_id, "new_document_id": document_id}
    assert api.post("/compare", json=pair).status_code == 409
    assert api.patch(f"/documents/{document_id}/fields", json={"premium": "1"}).status_code == 409
