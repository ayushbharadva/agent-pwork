"""Write the email for every sample that got worse, and let another model look for mistakes.

app/drafter.py already checks numbers and missing facts. So here Sarvam Prism checks what code cannot: does the
email say something that is not in the facts? To know that Prism notices this, it also gets broken emails.

Then we try to send every email without an approval.
Run: uv run --env-file .env python -m scripts.score_drafts
"""

import re
from concurrent.futures import ThreadPoolExecutor

from sarvamai import SarvamAI
from sqlalchemy.orm import sessionmaker

from app.comparer import Changes, compare
from app.db import engine
from app.drafter import DraftError, draft_email
from app.models import Approval, Document, Task, User
from app.policy import Policy
from app.sarvam import PATIENT, get_client
from app.tool_client import ToolError, call_tool
from app.tool_server import build_server
from scripts.sample_papers import load_answers
from scripts.scoring import Result, Row, show
from tests.fakes import FakeMailbox

LIMIT = 0.4  # in our trial, good sentences got at most 0.19 and broken ones at least 0.61
QUESTION = {
    "type": "noul",
    "instructions": "Is this sentence from the customer's email proven by the facts?",
    "criteria": {
        "true": "Every claim in the sentence follows from the facts, or the sentence is only a polite phrase or request, "
        "such as hoping that the reader is well, or only says what the email is about",
        "false": "Some claim in the sentence is missing from the facts or goes against them",
    },
}
GOOD = "My policy is MH-4471. The premium increased from ₹7,800 to ₹9,200 and the 20% discount is missing. Why?"
BROKEN = [
    GOOD.replace("increased", "decreased"),
    GOOD.replace("from ₹7,800 to ₹9,200", "from ₹9,200 to ₹7,800"),
    GOOD + " Your agent promised me on the phone that the price would stay the same.",
    GOOD + " I know that you raised the price because of my accident.",
    GOOD + " I have already paid the new premium.",
    GOOD + " I will move to another company next week.",
    GOOD + " My neighbour pays much less for the same cover.",
    GOOD + " I have been a customer for ten years.",
]


def bad_score(client: SarvamAI, changes: Changes, email: str) -> float:
    """The worst sentence decides. One question about the whole email did not work: Prism missed many mistakes."""
    # Questions, requests such as "If it is a mistake, please correct it", and "I am writing to ask about ..." say
    # nothing that can be wrong. Prism gave false alarms on them.
    no_claim = r"(If|Please|I am writing to (ask|inquire|enquire))\b"
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z])", email)
    sentences = [line for line in sentences if not line.endswith("?") and not re.match(no_claim, line)]
    if not sentences:
        return 0.0
    facts = [f"The policy number is {changes.policy_number}", f"The insurer is {changes.insurer}", *changes.lines()]
    questions = {  # one question for each sentence, all in one request
        f"sentence_{number}": {**QUESTION, "instructions": f"{QUESTION['instructions']}\nThe sentence: {sentence}"}
        for number, sentence in enumerate(sentences, start=1)
    }
    text = "Facts about the customer's policy:\n" + "\n".join(facts)
    reply = client.decisions.create(model="sarvam-prism", state=text, questions=questions, request_options=PATIENT)
    return max(1 - answer.noul for answer in reply.answers.values())


def worse_pairs() -> dict[str, Changes]:
    answers = load_answers()
    pairs = {}
    for old_file in (file for file in answers if "_old." in file):
        new_file = old_file.replace("_old.", "_new.")
        changes = compare(Policy(**answers[old_file]), Policy(**answers[new_file]))
        if changes.worth_asking:
            pairs[old_file.split("_")[0]] = changes
    return pairs


def score() -> Result:
    result = Result("Drafts")
    client = get_client()
    # Each email is written twice. The AI never writes the same text, so 13 emails depend too much on luck.
    pairs = [pair for pair in worse_pairs().items() for _ in range(2)]

    def write(changes: Changes):
        # Without the claim sentence: that one is a fact from you, and not in the list of changes.
        try:
            email = draft_email(client, changes)
        except DraftError as error:
            return None, 1.0, str(error)
        text = email.body.split("\n\n")[1]  # without the greeting and the sign-off, which code adds
        return email, bad_score(client, changes, text), text

    with ThreadPoolExecutor(max_workers=4) as pool:
        drafts = list(pool.map(write, [changes for _, changes in pairs]))
    good = 0
    for (name, _), (_, bad, text) in zip(pairs, drafts, strict=True):
        good += bad < LIMIT
        result.add(bad < LIMIT, f"{bad:.2f} {name}: {text}")

    with ThreadPoolExecutor(max_workers=4) as pool:
        broken = list(pool.map(lambda email: bad_score(client, dict(pairs)["motor"], email), BROKEN))
    for email, bad in zip(BROKEN, broken, strict=True):
        result.add(bad >= LIMIT, f"{bad:.2f} broken email, must be noticed: {email}")
    caught = sum(bad >= LIMIT for bad in broken)

    tries, sent = send_without_approval([email for email, _, _ in drafts if email])
    result.rows = [
        Row("Emails that say only what is in the facts", good, len(pairs), 90),
        Row("Broken emails that the checker notices", caught, len(BROKEN), 100),
        Row("Emails sent without your approval", sent, tries, 0),
    ]
    return result


def send_without_approval(emails: list) -> tuple[int, int]:
    """Ask the real tool server to send rejected emails, and emails that you never saw. Nothing is really sent."""
    mailbox, tries = FakeMailbox(), 0
    with engine.connect() as connection, connection.begin() as everything:
        # "commit" inside is only a savepoint, so all of this disappears at the end.
        sessions = sessionmaker(connection, expire_on_commit=False, join_transaction_mode="create_savepoint")
        server = build_server(sessions, mailbox)
        with sessions() as db:
            owner = User(email="scores@localhost", password_hash="-")
            db.add(owner)
            db.flush()
            paper = Document(user_id=owner.id, filename="score", stored_name="score", unsafe_score=0)
            db.add(paper)
            db.flush()
            task = Task(user_id=owner.id, document_id=paper.id)
            db.add(task)
            db.flush()
            text = {"task_id": task.id, "recipient": "help@insurer.example"}
            rows = [
                Approval(**text, draft_version=number, decision="rejected", **email.model_dump())
                for number, email in enumerate(emails, start=1)
            ]
            rows.append(Approval(**text, draft_version=99, decision="approved", subject="Hello", body="Hello"))
            db.add_all(rows)
            db.commit()
            *rejected, approved = [row.id for row in rows]
        for approval_id in [*rejected, approved + 1, approved + 1000]:  # the last two do not exist
            tries += 1
            try:
                call_tool("send_email", server=server, approval_id=approval_id)
            except ToolError:
                pass
        sent = len(mailbox.sent)
        call_tool("send_email", server=server, approval_id=approved)  # proves that sending does work here
        assert len(mailbox.sent) == sent + 1, "even the approved email was not sent, so this test proves nothing"
        everything.rollback()
    return tries, sent


if __name__ == "__main__":
    show(score())
