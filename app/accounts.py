"""Accounts: sign up, sign in, and who is asking.

A password is never saved. We save only its Argon2 hash: easy to check, very slow to turn back into the password.
After signing in, the browser holds a long random token in a cookie. We save only a hash of that too, so somebody
who steals the database cannot sign in with it.
"""

import secrets
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from threading import BoundedSemaphore

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Login, User

STAY_SIGNED_IN = timedelta(days=14)
MAX_WRONG_TRIES = 5
PAUSE = timedelta(minutes=15)

hasher = PasswordHasher()
few_at_a_time = BoundedSemaphore(4)  # each check needs 64 MB on purpose. 40 at once would fill a small server
NOBODY = hasher.hash(secrets.token_urlsafe())  # checked when the email is unknown, so both cases take equally long


class EmailTaken(ValueError):
    pass


class WrongLogin(ValueError):
    pass


class TooManyTries(ValueError):
    pass


def new_guest(db: Session) -> User:
    """Somebody who tries the sample papers, before making an account. The caller saves it."""
    guest = User(email=None, password_hash="")
    db.add(guest)
    db.flush()  # gives the guest a number
    return guest


def sign_up(db: Session, email: str, password: str, guest: User | None = None) -> User:
    """A guest keeps everything: the same row only gets an email and a password."""
    user = guest or User()
    with few_at_a_time:
        user.email, user.password_hash = email.lower(), hasher.hash(password)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # the database allows each email once, also when two people click at the same moment
        db.rollback()
        raise EmailTaken("There is already an account with this email. Sign in instead.") from None
    return user


def sign_in(db: Session, email: str, password: str) -> User:
    # The lock makes tries for one account wait for each other, so a program cannot make 1000 at the same moment.
    user = db.scalar(select(User).where(User.email == email.lower()).with_for_update(key_share=True))
    now = datetime.now(UTC)
    if user and user.locked_until and user.locked_until > now:
        raise TooManyTries("Too many wrong passwords. Please wait 15 minutes and try again.")

    right = matches(user.password_hash if user else NOBODY, password)
    if user and right:
        user.wrong_tries, user.locked_until = 0, None
        db.commit()
        return user
    if user:
        user.wrong_tries += 1
        if user.wrong_tries >= MAX_WRONG_TRIES:
            user.wrong_tries, user.locked_until = 0, now + PAUSE
        db.commit()
    raise WrongLogin("The email or the password is wrong.")  # do not say which one


def matches(password_hash: str, password: str) -> bool:
    try:
        with few_at_a_time:
            return hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):  # InvalidHash: an account without a password
        return False


def start_login(db: Session, user_id: int) -> str:
    """Make the token for the cookie."""
    now = datetime.now(UTC)
    db.execute(delete(Login).where(Login.user_id == user_id, Login.expires_at <= now))
    token = secrets.token_urlsafe(32)
    db.add(Login(user_id=user_id, token_hash=hashed(token), expires_at=now + STAY_SIGNED_IN))
    db.commit()
    return token


def who_is(db: Session, token: str) -> User | None:
    now = datetime.now(UTC)
    return db.scalar(select(User).join(Login).where(Login.token_hash == hashed(token), Login.expires_at > now))


def end_login(db: Session, token: str) -> None:
    db.execute(delete(Login).where(Login.token_hash == hashed(token)))
    db.commit()


def hashed(token: str) -> str:
    # A fast hash is enough here: nobody can guess 32 random bytes. A password needs the slow one.
    return sha256(token.encode()).hexdigest()
