"""What the agent may do in the outside world. Every action starts from an approval, never from free text."""

import uuid
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app import config
from app.mailbox import Mailbox, Reply
from app.models import Action, Approval, FollowUp


class NotApproved(Exception):
    pass


def send_email(db: Session, mailbox: Mailbox, approval_id: int) -> datetime:
    """Send exactly the text you approved, to exactly the address you approved, and only once."""
    approval = find_approval(db, approval_id)
    key = {"approval_id": approval.id, "tool": "send_email", "unique_key": uuid.uuid4().hex}
    db.execute(insert(Action).values(key).on_conflict_do_nothing())  # a second try keeps the first key
    db.commit()  # the key is safe before anything is sent

    # A second call at the same moment waits here, until the first one is done.
    mine = select(Action).where(Action.approval_id == approval.id, Action.tool == "send_email").with_for_update()
    action = db.scalar(mine)
    if action.done_at is None:
        # New, or we stopped halfway last time. Then only the mail server knows if the email went out.
        if not mailbox.has(message_id(action)):
            mailbox.send(write_message(action))
        action.done_at = datetime.now(UTC)
        db.commit()
    return action.done_at


def add_reminder(db: Session, approval_id: int, minutes: int) -> datetime:
    """Remember to look for a reply, some time after the email was sent. A second call changes nothing."""
    find_approval(db, approval_id)
    sent_at = db.scalar(select(Action.done_at).where(Action.approval_id == approval_id, Action.tool == "send_email"))
    if sent_at is None:
        raise NotApproved(f"The email of approval {approval_id} was not sent yet")
    run_at = sent_at + timedelta(minutes=minutes)
    db.execute(insert(FollowUp).values(approval_id=approval_id, run_at=run_at).on_conflict_do_nothing())
    db.commit()
    return db.scalar(select(FollowUp.run_at).where(FollowUp.approval_id == approval_id))


def read_replies(db: Session, mailbox: Mailbox, task_id: int) -> list[Reply]:
    """The answers to all emails of one task."""
    sent = select(Action).join(Action.approval).where(Approval.task_id == task_id, Action.tool == "send_email")
    return mailbox.replies({message_id(action) for action in db.scalars(sent)})


def find_approval(db: Session, approval_id: int) -> Approval:
    approval = db.get(Approval, approval_id)
    if approval is None or approval.decision != "approved":
        raise NotApproved(f"There is no approval {approval_id}, so nothing was done")
    return approval


def write_message(action: Action) -> EmailMessage:
    approval = action.approval
    message = EmailMessage()
    message["From"] = config.MAIL_FROM
    message["To"] = approval.recipient
    message["Subject"] = " ".join(approval.subject.split())  # a subject has only one line
    message["Message-ID"] = message_id(action)
    message.set_content(approval.body)
    return message


def message_id(action: Action) -> str:
    return f"<{action.unique_key}@agent-pwork.example>"
