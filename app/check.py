"""Milestone 1: the renewal checker in the terminal.

Run: uv run --env-file .env check samples/motor_old.pdf samples/motor_new.pdf --name "R. Mehta"
"""

import argparse
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.checker import fields_to_confirm, invalid_fields
from app.comparer import compare
from app.drafter import DraftError, draft_email
from app.policy import Policy
from app.reader import FILE_TYPES, ReadField, read_paper
from app.sarvam import get_client


def confirm(fields: list[ReadField], paper: str, ask: Callable[[str], str] = input) -> Policy:
    """Ask you about every unsure field, then return a policy we can trust."""
    values = {field.name: field.value for field in fields}
    for name, reason in fields_to_confirm(fields).items():
        while True:
            answer = ask(
                f"{paper}: {name} was read as {values[name]!r} ({reason}).\n"
                "  Press Enter if it is right, or type the correct value: "
            ).strip()
            value = answer.replace(",", "") if name == "premium" else answer
            candidate = {**values, name: value or values[name]}
            if name not in invalid_fields([ReadField(n, v, 1, None) for n, v in candidate.items()]):
                values = candidate
                break
            print("  That is not a valid value. Dates look like 2027-01-12.")
    return Policy(**values)


def paper(text: str) -> Path:
    path = Path(text)
    if not path.is_file():
        raise argparse.ArgumentTypeError(f"file not found: {text}")
    if path.suffix.lower() not in FILE_TYPES:
        raise argparse.ArgumentTypeError(f"use a PDF, JPG or PNG file, not {path.suffix or text}")
    return path


def main() -> None:
    parser = argparse.ArgumentParser(prog="check", description="Compare an old policy with its renewal")
    parser.add_argument("old", type=paper, help="the policy you have now")
    parser.add_argument("new", type=paper, help="the renewal notice")
    parser.add_argument("--name", help="your name, for the end of the email")
    args = parser.parse_args()

    try:
        run(args.old, args.new, args.name)
    except EOFError:
        raise SystemExit("\nStopped: some fields need your answer, so run this in a terminal.") from None
    except (DraftError, RuntimeError, TimeoutError, ValueError) as error:
        raise SystemExit(f"Stopped: {error}") from None


def run(old_path: Path, new_path: Path, name: str | None) -> None:
    client = get_client()
    print("Reading both papers...")
    with ThreadPoolExecutor(max_workers=2) as pool:
        old_fields, new_fields = pool.map(lambda path: read_paper(client, path), (old_path, new_path))
    changes = compare(confirm(old_fields, old_path.name), confirm(new_fields, new_path.name))

    print(f"\nWHAT CHANGED: {changes.insurer}, policy {changes.policy_number}")
    for line in changes.lines() or ["Nothing changed"]:
        print(f"  - {line}")
    if not changes.worth_asking:
        print("\nNo email needed.")
        return

    print("\nWriting the draft...")
    email = draft_email(client, changes, name)
    print(f"\nDRAFT EMAIL (not sent)\nSubject: {email.subject}\n\n{email.body}")


if __name__ == "__main__":
    main()
