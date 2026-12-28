"""Tell you the result in your own language, as text and as a voice.

Python writes the sentences in English, Sarvam translates them, and code checks that no number changed.
Each text is saved, so we pay once for a translation and once for a voice.
"""

import base64
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor

from sarvamai import SarvamAI
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Document, Spoken, Task

LANGUAGES = {
    "en-IN": "English",
    "hi-IN": "Hindi",
    "bn-IN": "Bengali",
    "gu-IN": "Gujarati",
    "kn-IN": "Kannada",
    "ml-IN": "Malayalam",
    "mr-IN": "Marathi",
    "od-IN": "Odia",
    "pa-IN": "Punjabi",
    "ta-IN": "Tamil",
    "te-IN": "Telugu",
}
# Tried on 28 December 2026: Sarvam Translate writes full sentences, Mayura mixes in English words. So Mayura is the spare one.
MODELS = ("sarvam-translate:v1", "mayura:v1")
# What to say at the end, so that you know if you must do something.
NEXT = {
    "waiting_for_approval": "I have written an email to your insurance company. I will not send it without your approval.",
    "waiting_for_reply": "The email to your insurance company was sent. Now we wait for the answer.",
    "replied": "Your insurance company has answered the email.",
}


def sentences(changes: dict[str, str], status: str) -> list[str]:
    """What to say, in English. Short and plain, because somebody will hear it only once."""
    lines = []
    for line in changes.values():
        # "Premium went up by ₹1,400 (17.9%): from ₹7,800 to ₹9,200" is good to read, but hard to hear.
        line = re.sub(r"(?: \([\d.]+%\))?: from (\S+) to (\S+)", r". It was \1, and now it is \2", line)
        line = line.replace(": it was", ". It was")
        lines.append(f"The {line[0].lower()}{line[1:]}.")
    return [*lines, *([NEXT[status]] if status in NEXT else [])]


def explain(db: Session, sarvam: SarvamAI, task_id: int, language: str, lines: list[str]) -> Spoken:
    """The text in this language. It is translated only the first time."""
    if saved := find(db, task_id, language, lines):
        return saved
    english = text = " ".join(lines)
    if language != "en-IN":
        # Each line alone: together, a translation once mixed up the premium and the discount.
        with ThreadPoolExecutor(len(lines)) as pool:
            text = " ".join(pool.map(lambda line: translate(sarvam, line, language), lines))
    row = {"task_id": task_id, "language": language, "english": english, "text": text}
    db.execute(insert(Spoken).values(row).on_conflict_do_nothing())  # two clicks at the same moment
    db.commit()
    return find(db, task_id, language, lines)


def say(db: Session, sarvam: SarvamAI, spoken: Spoken) -> bytes:
    """The same text as an mp3. The voice is made only the first time."""
    if spoken.audio is None:
        answer = sarvam.text_to_speech.convert(
            text=for_the_voice(spoken.text),
            language_code=spoken.language,
            model="bulbul:v3",
            speaker="ishita",  # one of the voices that Sarvam shows for all of our languages
            output_audio_codec="mp3",
        )
        spoken.audio = base64.b64decode(answer.audios[0])
        db.commit()
    return spoken.audio


def for_the_voice(text: str) -> str:
    """In Gujarati an ending is glued to the number: "₹1,400નો". The voice then said "one rupee 400". A space helps."""
    return re.sub(r"(?<=\d)(?=[^\W\d_])", " ", text)


def find(db: Session, task_id: int, language: str, lines: list[str]) -> Spoken | None:
    # populate_existing: another visitor may have added the voice a moment ago.
    query = db.query(Spoken).populate_existing()
    return query.filter_by(task_id=task_id, language=language, english=" ".join(lines)).one_or_none()


def borrow(db: Session, task_id: int, language: str, lines: list[str]) -> None:
    """The result of the sample papers is the same for everybody. So take the text and the voice of another visitor."""
    query = select(Spoken).join(Task).join(Document).where(Document.sample, Spoken.task_id != task_id)
    same = query.where(Spoken.language == language, Spoken.english == " ".join(lines))
    if other := db.scalar(same.order_by(Spoken.audio.is_(None)).limit(1)):  # best is one with a voice
        found = {"text": other.text, "audio": other.audio}
        row = {"task_id": task_id, "language": language, "english": other.english, **found}
        db.execute(insert(Spoken).values(row).on_conflict_do_update(constraint="uq_spoken_task_id", set_=found))
        db.commit()


def translate(sarvam: SarvamAI, english: str, language: str) -> str:
    for model in MODELS:
        text = sarvam.text.translate(
            input=english,
            source_language_code="en-IN",
            target_language_code=language,
            model=model,
            numerals_format="international",
        ).translated_text
        if numbers(text) == numbers(english):
            return text
    raise RuntimeError(f"The numbers changed in the translation to {language}")


def numbers(text: str) -> list[str]:
    """All numbers in a text, in order of size. "₹1,400", "1400" and "१४००" are the same number."""
    plain = "".join(str(unicodedata.digit(letter)) if letter.isdigit() else letter for letter in text)
    return sorted(re.findall(r"\d+(?:\.\d+)?", re.sub(r"(?<=\d),(?=\d)", "", plain)))
