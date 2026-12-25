"""Write the email to the insurer. The AI writes the words, code checks the facts."""

import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sarvamai import SarvamAI

from app.comparer import Changes, rupees
from app.llm import ask_model, numbers_in
from app.policy import Policy

TRIES = 3
# Code adds this sentence, not the AI, so it can never turn "no claim" into "a claim".
CLAIM_LINES = {
    None: "",
    False: "I did not make a claim last year.",
    True: "I made a claim last year. Please tell me how much of the change comes from it.",
}
RULES = """You write short, polite emails for a customer to their insurance company.
Rules:
- Use only the facts you are given. Do not add any other fact, number, date or reason.
- Always name the policy number, and every change in the facts with its old and new value.
- Never say whether the customer made a claim. You do not know that.
- Ask only what is listed under "Ask". Do not bring up anything else.
- Write as the customer ("my policy"). Use 2 to 4 simple sentences.
- Start directly with the first sentence. The greeting ("Dear ...") and the sign-off are added later, so do not write them.
- Leave no blanks to fill in."""


class Email(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    # The descriptions are sent to the AI together with the schema.
    subject: str = Field(min_length=1, description="Short subject line")
    body: str = Field(min_length=1, description="The complete message in 2 to 4 full sentences, without a greeting")


class DraftError(RuntimeError):
    """The AI could not write a draft that passes our checks."""


def draft_email(
    client: SarvamAI, changes: Changes, name: str | None = None, made_claim: bool | None = None
) -> Email:
    facts = "\n".join([f"Policy number: {changes.policy_number}", *changes.lines()])
    request = f"Facts:\n{facts}\n\nAsk:\n" + "\n".join(questions(changes, made_claim))

    problems = []
    for _ in range(TRIES):  # after the first try, the problems are explained
        # Start fresh each time. When the AI sees its own bad draft, it tends to repeat it.
        note = f"\n\nYour last draft was refused: {'; '.join(problems)}." if problems else ""
        reply = ask_model(client, RULES, request + note, Email)
        try:
            draft = Email.model_validate_json(reply)
        except ValidationError:
            problems = ["the reply was not JSON with a subject and a body"]
        else:
            draft.body = remove_greeting(draft.body)
            problems = find_problems(draft, changes, facts) + find_missing(draft, changes)
            if not problems:
                return complete(draft, changes, name, made_claim)
    raise DraftError(f"No safe draft after {TRIES} tries: " + "; ".join(problems))


def questions(changes: Changes, made_claim: bool | None = None) -> list[str]:
    """Code decides what to ask. The AI only puts it into words."""
    asks = []
    if changes.premium_change > 0:
        asks.append("Why did the premium go up?")
    if changes.new_discount < changes.old_discount:
        asks.append("Why did the discount change?")
        if not made_claim:  # after a claim, losing the discount is probably not a mistake
            asks[-1] += " If it is a mistake, please correct the premium."
    return asks


def remove_greeting(body: str) -> str:
    """The AI often adds "Dear Sir," even when told not to. We add our own."""
    rest = re.sub(r"^(dear|hello|hi)\b[^,\n]{0,60}[,\n]\s*", "", body, flags=re.IGNORECASE)
    return rest[:1].upper() + rest[1:]


def find_problems(draft: Email, changes: Changes, facts: str) -> list[str]:
    text = f"{draft.subject}\n{draft.body}"
    problems = []
    if unknown := numbers_in(text) - numbers_in(facts):
        problems.append(f"these numbers are not in the facts: {', '.join(sorted(unknown))}")
    if re.search(r"\[.*?\]|<.*?>|_{3,}", text):
        problems.append("it has a blank to fill in")
    if re.match(r"(dear|hello|hi)\b", draft.body, re.IGNORECASE):
        problems.append("it starts with a greeting")
    if re.search(r"\b(regards|sincerely|yours truly|best wishes)\b|\b(best|thanks|thank you),?\s*$", draft.body, re.IGNORECASE):
        problems.append("it has a sign-off")
    if swapped := swapped_amounts(text, changes):
        problems.append(f"it says '{swapped}', but that is the wrong way around")
    for word in ("discount", "claim"):
        if word in text.lower() and word not in facts.lower():
            problems.append(f"it talks about a {word}, which is not in the facts")
    return problems


def swapped_amounts(text: str, changes: Changes) -> str | None:
    """Happened in testing: "the premium went up from ₹1,24,000 to ₹1,12,500". Both numbers are real facts."""
    plain = text.replace(",", "")
    if changes.premium_change:
        for word, wrong in (("from", changes.new_premium), ("to", changes.old_premium)):
            if match := re.search(rf"\b(?<!compared ){word} (₹|Rs\.? ?)?{re.escape(rupees(wrong).lstrip('₹').replace(',', ''))}(?![\d.]*\d)", plain):
                return match[0]
    return None


def find_missing(draft: Email, changes: Changes) -> list[str]:
    """The body must mention every change, or the email is useless."""
    needed = [changes.policy_number]
    if changes.premium_change:
        needed += [rupees(changes.old_premium), rupees(changes.new_premium)]
    if changes.new_discount != changes.old_discount:
        needed.append("discount")
    body = draft.body.lower().replace(",", "")
    return [f"the body must mention {item}" for item in needed if item.lower().replace(",", "").lstrip("₹") not in body]


def write_reminder(policy: Policy, first: Email, sent_at: str, name: str | None) -> Email:
    """No AI needed: it says when you wrote, and repeats your first email."""
    day = f"{datetime.fromisoformat(sent_at).astimezone():%d %B %Y}".lstrip("0")
    parts = [
        f"Dear {policy.insurer} team,",
        f"On {day} I wrote to you about my policy {policy.policy_number}. I have not received a reply yet. "
        "Please answer my questions. You find my first email below.",
        sign_off(policy.policy_number, name),
        f"--- My email of {day} ---\n{first.body}",
    ]
    return Email(subject=f"Reminder: {first.subject}", body="\n\n".join(parts))


def sign_off(policy_number: str, name: str | None) -> str:
    return f"Regards,\n{name or f'Policy holder, {policy_number}'}"


def complete(draft: Email, changes: Changes, name: str | None, made_claim: bool | None) -> Email:
    """Add the parts that need no AI: the greeting, the claim and your name."""
    parts = [f"Dear {changes.insurer} team,", draft.body, CLAIM_LINES[made_claim], sign_off(changes.policy_number, name)]
    return Email(subject=draft.subject, body="\n\n".join(part for part in parts if part))
