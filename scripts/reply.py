"""Play the insurer: answer the newest email in the test inbox.

Run: uv run python -m scripts.reply "We added your discount again."
"""

import sys
from email.message import EmailMessage

import httpx

from app import config
from app.mailbox import Mailbox


def main() -> None:
    query = {"query": f"from:{config.MAIL_FROM}", "limit": 1}
    newest = httpx.get(f"{config.MAIL_API}/search", params=query).raise_for_status().json()["messages"]
    if not newest:
        sys.exit("There is no email to answer yet")
    message = EmailMessage()
    message["From"], message["To"] = newest[0]["To"][0]["Address"], config.MAIL_FROM
    message["Subject"] = f"Re: {newest[0]['Subject']}"
    message["In-Reply-To"] = f"<{newest[0]['MessageID']}>"
    message.set_content(" ".join(sys.argv[1:]) or "We added your discount again. Your new premium is ₹7,800.")
    Mailbox().send(message)
    print(f"Answered: {newest[0]['Subject']}")


if __name__ == "__main__":
    main()
