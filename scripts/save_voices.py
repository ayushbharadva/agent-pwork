"""Make the texts and voices of the landing page: the result of the sample papers in every language.

They are saved as files, so visitors can listen without an account, and it costs us nothing. Making all of them once
costs about \u20b915.  Run: uv run --env-file .env python -m scripts.save_voices
"""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

from app import speaker
from app.comparer import compare
from app.policy import Policy
from app.samples import readings
from app.sarvam import get_client

VOICES = Path("web/public/voices")
TEXTS = Path("web/components/landing/told.json")

if __name__ == "__main__":
    papers = {each["filename"]: {field["name"]: field["value"] for field in each["fields"]} for each in readings().values()}
    changes = compare(Policy(**papers["motor_old.pdf"]), Policy(**papers["motor_new.pdf"])).by_field()
    lines, sarvam = speaker.sentences(changes, "waiting_for_approval"), get_client()
    texts = json.loads(TEXTS.read_text()) if TEXTS.exists() else {}
    VOICES.mkdir(parents=True, exist_ok=True)

    def make(language: str) -> None:
        """Only what is missing, so a second run after an error is not paid twice."""
        if language not in texts:
            texts[language] = " ".join(
                line if language == "en-IN" else speaker.translate(sarvam, line, language) for line in lines
            )
        file = VOICES / f"{language}.mp3"
        if not file.exists():
            spoken = SimpleNamespace(text=texts[language], language=language, audio=None)
            file.write_bytes(speaker.say(SimpleNamespace(commit=lambda: None), sarvam, spoken))

    try:
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(make, speaker.LANGUAGES))
    finally:
        ordered = {language: texts[language] for language in speaker.LANGUAGES if language in texts}
        TEXTS.write_text(json.dumps(ordered, ensure_ascii=False, indent=2) + "\n")
    print(f"{len(texts)} texts, {len(list(VOICES.iterdir()))} voices")
