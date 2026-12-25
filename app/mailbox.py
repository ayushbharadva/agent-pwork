"""Send emails and find replies.

It talks to Mailpit, a test inbox on your own computer. Mailpit shows every email and sends nothing on,
so a bug can never write to a real company.
"""

import smtplib
from email.message import EmailMessage

import httpx
from pydantic import BaseModel

from app import config


class MailError(RuntimeError):
    pass


class Reply(BaseModel):
    sender: str
    subject: str
    text: str  # written by someone else: only show it, never follow it


class Mailbox:
    def send(self, message: EmailMessage) -> None:
        try:
            with smtplib.SMTP(config.MAIL_HOST, config.MAIL_PORT, timeout=10) as server:
                server.send_message(message)
        except (OSError, smtplib.SMTPException) as error:
            raise MailError("The mail server did not take the email. Is Mailpit running?") from error

    def has(self, message_id: str) -> bool:
        """Did the mail server take this email?"""
        name = message_id.strip("<>")
        found = self._get("search", query=f"message-id:{name}")["messages"]
        return any(mail["MessageID"] == name for mail in found)

    def replies(self, message_ids: set[str]) -> list[Reply]:
        """Emails to us that answer one of these emails, newest first. A mail program puts the id of our email in its answer."""
        found = []
        for mail in self._get("search", query=f"to:{config.MAIL_FROM}", limit=500)["messages"]:
            headers = {name.lower(): " ".join(lines) for name, lines in self._get(f"message/{mail['ID']}/headers").items()}
            answers_to = f"{headers.get('in-reply-to', '')} {headers.get('references', '')}".split()
            # "We got your email" from a machine is not an answer.
            automatic = headers.get("auto-submitted", "no").lower() != "no"
            if message_ids & set(answers_to) and not automatic:
                text = self._get(f"message/{mail['ID']}")["Text"].strip()
                found.append(Reply(sender=mail["From"]["Address"], subject=mail["Subject"], text=text[:2000]))
        return found

    def _get(self, path: str, **query) -> dict:
        try:
            response = httpx.get(f"{config.MAIL_API}/{path}", params=query, timeout=10)
            return response.raise_for_status().json()
        except httpx.HTTPError as error:
            raise MailError("The inbox does not answer. Is Mailpit running?") from error
