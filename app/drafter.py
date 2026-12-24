"""Write the email to the insurer. The AI writes the words, code checks the facts."""

import re

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sarvamai import SarvamAI

from app.comparer import Changes, rupees

MODEL = "sarvam-105b"
RULES = """You write short, polite emails for a customer to their insurance company.
Rules:
- Use only the facts you are given. Do not add any other fact, number, date or reason.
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


def draft_email(client: SarvamAI, changes: Changes, name: str | None = None) -> Email:
    facts = "\n".join([f"Policy number: {changes.policy_number}", *changes.lines()])
    request = f"Facts:\n{facts}\n\nAsk:\n" + "\n".join(questions(changes))

    problems = []
    for _ in range(2):  # one try, and one more with the problems explained
        # Start fresh each time. When the AI sees its own bad draft, it tends to repeat it.
        note = f"\n\nYour last draft was refused: {'; '.join(problems)}." if problems else ""
        reply = ask_model(
            client, [{"role": "system", "content": RULES}, {"role": "user", "content": request + note}]
        )
        try:
            draft = Email.model_validate_json(reply)
        except ValidationError:
            problems = ["the reply was not JSON with a subject and a body"]
        else:
            draft.body = remove_greeting(draft.body)
            problems = find_problems(draft, facts) + find_missing(draft, changes)
            if not problems:
                return add_greeting(draft, changes, name)
    raise DraftError("No safe draft after 2 tries: " + "; ".join(problems))


def questions(changes: Changes) -> list[str]:
    """Code decides what to ask. The AI only puts it into words."""
    asks = []
    if changes.premium_change > 0:
        asks.append("Why did the premium go up?")
    if changes.new_discount < changes.old_discount:
        asks.append("Why did the discount change? If it is a mistake, please correct the premium.")
    return asks


def ask_model(client: SarvamAI, messages: list[dict]) -> str:
    response = client.chat.completions_v2(
        model=MODEL,
        messages=messages,
        response_format={
            "type": "json_schema",
            "json_schema": {"name": "email", "strict": True, "schema": Email.model_json_schema()},
        },
        max_tokens=2000,
    )
    return response.choices[0].message.content or ""


def remove_greeting(body: str) -> str:
    """The AI often adds "Dear Sir," even when told not to. We add our own."""
    rest = re.sub(r"^(dear|hello|hi)\b[^,\n]{0,60}[,\n]\s*", "", body, flags=re.IGNORECASE)
    return rest[:1].upper() + rest[1:]


def find_problems(draft: Email, facts: str) -> list[str]:
    text = f"{draft.subject}\n{draft.body}"
    problems = []
    if unknown := numbers_in(text) - numbers_in(facts):
        problems.append(f"these numbers are not in the facts: {', '.join(sorted(unknown))}")
    if re.search(r"\[.*?\]|<.*?>|_{3,}", text):
        problems.append("it has a blank to fill in")
    if re.match(r"(dear|hello|hi)\b", draft.body, re.IGNORECASE):
        problems.append("it starts with a greeting")
    if re.search(r"\b(regards|sincerely|yours truly)\b", draft.body, re.IGNORECASE):
        problems.append("it has a sign-off")
    for word in ("discount", "claim"):
        if word in text.lower() and word not in facts.lower():
            problems.append(f"it talks about a {word}, which is not in the facts")
    return problems


def find_missing(draft: Email, changes: Changes) -> list[str]:
    """The body must mention every change, or the email is useless."""
    needed = [changes.policy_number]
    if changes.premium_change:
        needed += [rupees(changes.old_premium), rupees(changes.new_premium)]
    if changes.new_discount != changes.old_discount:
        needed.append("discount")
    body = draft.body.lower().replace(",", "")
    return [f"the body must mention {item}" for item in needed if item.lower().replace(",", "").lstrip("₹") not in body]


def numbers_in(text: str) -> set[str]:
    """Every number, without commas: '₹9,200 (17.9%)' gives {'9200', '17.9'}."""
    return {number.replace(",", "") for number in re.findall(r"\d+(?:,\d+)*(?:\.\d+)?", text)}


def add_greeting(draft: Email, changes: Changes, name: str | None) -> Email:
    sign_off = name or f"Policy holder, {changes.policy_number}"
    return Email(
        subject=draft.subject,
        body=f"Dear {changes.insurer} team,\n\n{draft.body}\n\nRegards,\n{sign_off}",
    )
