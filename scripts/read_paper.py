"""Read one paper and print its fields.

Run: uv run --env-file .env python -m scripts.read_paper samples/motor_new.pdf
"""

import sys
from pathlib import Path

from app.checker import fields_to_confirm
from app.reader import read_paper
from app.sarvam import get_client


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m scripts.read_paper <file>")
    fields = read_paper(get_client(), Path(sys.argv[1]))
    reasons = fields_to_confirm(fields)
    for field in fields:
        note = f"PLEASE CONFIRM: {reasons[field.name]}" if field.name in reasons else "ok"
        print(f"{field.name:17} {field.value!s:27} {field.confidence:4.0%}  page {field.page}  {note}")


if __name__ == "__main__":
    main()
