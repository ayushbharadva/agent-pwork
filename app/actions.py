"""What the agent may do in the outside world. Every action starts from an approval, never from free text."""

from datetime import datetime, timedelta
from email.message import EmailMessage

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app import config
from app.mailbox import Mailbox, Reply
from app.models import Approval, FollowUp


class NotApproved(Exception):
    pass


def send_email(db: Session, mailbox: Mailbox, approval_id: int) -> None:
    """Send exactly the text you approved, to exactly the address you approved."""
    approval = find_approval(db, approval_id)
    mailbox.send(write_message(approval))


def add_reminder(db: Session, approval_id: int, minutes: int) -> datetime:
    """Remember to look for a reply later. A second call changes nothing."""
    approval = find_approval(db, approval_id)
    run_at = approval.decided_at + timedelta(minutes=minutes)
    db.execute(insert(FollowUp).values(approval_id=approval.id, run_at=run_at).on_conflict_do_nothing())
    db.commit()
    return db.scalar(select(FollowUp.run_at).where(FollowUp.approval_id == approval.id))


def read_replies(db: Session, mailbox: Mailbox, task_id: int) -> list[Reply]:
    """The answers to all emails of one task."""
    approvals = db.scalars(select(Approval).where(Approval.task_id == task_id, Approval.decision == "approved"))
    return mailbox.replies({message_id(approval) for approval in approvals})


def find_approval(db: Session, approval_id: int) -> Approval:
    approval = db.get(Approval, approval_id)
    if approval is None or approval.decision != "approved":
        raise NotApproved(f"There is no approval {approval_id}, so nothing was done")
    return approval


def write_message(approval: Approval) -> EmailMessage:
    message = EmailMessage()
    message["From"] = config.MAIL_FROM
    message["To"] = approval.recipient
    message["Subject"] = " ".join(approval.subject.split())  # a subject has only one line
    message["Message-ID"] = message_id(approval)
    message.set_content(approval.body)
    return message


def message_id(approval: Approval) -> str:
    return f"<approval-{approval.id}@agent-pwork.example>"
