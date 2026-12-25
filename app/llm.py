"""Talk to Sarvam 105B, the model that writes text. The email and the answers both use this."""

import re

from pydantic import BaseModel
from sarvamai import SarvamAI

from app import monitor
from app.sarvam import PATIENT

MODEL = "sarvam-105b"


def ask_model(client: SarvamAI, rules: str, request: str, shape: type[BaseModel]) -> str:
    """Return JSON text in the given shape, quickly. The caller must still check it."""
    schema = {"name": shape.__name__.lower(), "strict": True, "schema": shape.model_json_schema()}
    return _chat(client, rules, request, max_tokens=2000, response_format={"type": "json_schema", "json_schema": schema})


def ask_model_to_think(client: SarvamAI, rules: str, request: str) -> str:
    """The model thinks first, so it is slower (4 to 9 seconds) but makes fewer mistakes.

    A fixed JSON shape turns the thinking off, so the rules must show the shape with an example.
    The thinking counts as tokens too, so the limit is high.
    """
    text = _chat(client, rules, request, max_tokens=8000, temperature=0)
    return text[text.find("{") : text.rfind("}") + 1]  # only the JSON, without words around it


def _chat(client: SarvamAI, rules: str, request: str, **options) -> str:
    messages = [{"role": "system", "content": rules}, {"role": "user", "content": request}]
    with monitor.call("write text", "generation", model=MODEL, input=messages) as record:
        response = client.chat.completions_v2(model=MODEL, messages=messages, request_options=PATIENT, **options)
        text = response.choices[0].message.content or ""
        record.update(output=text, **monitor.cost(MODEL, getattr(response, "usage", None)))
    return text


def numbers_in(text: str) -> set[str]:
    """Every number, without commas: '₹9,200 (17.9%)' gives {'9200', '17.9'}."""
    return {number.replace(",", "") for number in re.findall(r"\d+(?:,\d+)*(?:\.\d+)?", text)}
