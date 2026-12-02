"""Accounts, password hashing and bearer-token sessions.

Passwords are stored as PBKDF2-HMAC-SHA256 with a random salt (stdlib only, no
extra dependency). Sessions are opaque random tokens kept in the database, so a
row delete signs the account out and no signing secret has to be managed.

Every farmer profile carries an `account_id`; the helpers at the bottom of this
module are the single place that decides whether an account may touch a farmer,
crop or observation.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, Header, HTTPException
from sqlalchemy import delete
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (
    Account,
    AuthSession,
    AuthToken,
    Farmer,
    FarmerCrop,
    FolkObservation,
)

PBKDF2_ROUNDS = 200_000
SESSION_DAYS = 30
PURPOSE_VERIFY = "verify_email"
PURPOSE_RESET = "reset_password"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
MIN_PASSWORD_LENGTH = 8


def normalise_email(email: str) -> str:
    return (email or "").strip().lower()


def validate_email(email: str) -> str:
    value = normalise_email(email)
    if not EMAIL_RE.match(value):
        raise HTTPException(status_code=400, detail="Enter a valid email address.")
    return value


def validate_password(password: str) -> str:
    if len(password or "") < MIN_PASSWORD_LENGTH:
        raise HTTPException(
            status_code=400,
            detail=f"Password must be at least {MIN_PASSWORD_LENGTH} characters.",
        )
    return password


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), PBKDF2_ROUNDS
    )
    return f"pbkdf2_sha256${PBKDF2_ROUNDS}${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, rounds, salt, expected = stored.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt), int(rounds)
        )
        return hmac.compare_digest(digest.hex(), expected)
    except (ValueError, TypeError):
        return False


def create_session(db: Session, account: Account) -> str:
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    db.add(
        AuthSession(
            token=token,
            account_id=account.id,
            created_at=now,
            expires_at=now + timedelta(days=SESSION_DAYS),
        )
    )
    account.last_login_at = now
    db.commit()
    return token


def account_for_token(db: Session, token: str) -> Account | None:
    if not token:
        return None
    session = db.get(AuthSession, token)
    if session is None:
        return None
    expires = session.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires < datetime.now(timezone.utc):
        db.delete(session)
        db.commit()
        return None
    return db.get(Account, session.account_id)


def get_current_account(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> Account:
    token = ""
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    account = account_for_token(db, token)
    if account is None:
        raise HTTPException(
            status_code=401,
            detail="Sign in to continue.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return account


def _token_hash(token: str) -> str:
    return hashlib.sha256((token or "").encode("utf-8")).hexdigest()


def issue_token(db: Session, account: Account, purpose: str, hours: int) -> str:
    """Create a single-use token; any older token for the same purpose is dropped."""
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    db.execute(
        delete(AuthToken).where(
            AuthToken.account_id == account.id, AuthToken.purpose == purpose
        )
    )
    db.add(
        AuthToken(
            token_hash=_token_hash(token),
            account_id=account.id,
            purpose=purpose,
            created_at=now,
            expires_at=now + timedelta(hours=hours),
        )
    )
    db.commit()
    return token


def token_account(db: Session, token: str, purpose: str) -> Account | None:
    """Consume a single-use token. Returns the account it belongs to, or None."""
    row = db.get(AuthToken, _token_hash(token))
    if row is None or row.purpose != purpose or row.used_at is not None:
        return None
    expires = row.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires < datetime.now(timezone.utc):
        return None
    account = db.get(Account, row.account_id)
    if account is None:
        return None
    row.used_at = datetime.now(timezone.utc)
    return account


def mark_email_verified(db: Session, account: Account) -> None:
    account.email_verified = True
    account.email_verified_at = datetime.now(timezone.utc)
    db.commit()


def set_password(db: Session, account: Account, password: str) -> None:
    """Set a new password and sign the account out everywhere."""
    account.password_hash = hash_password(password)
    db.execute(delete(AuthSession).where(AuthSession.account_id == account.id))
    db.commit()


def owned_farmer(db: Session, account: Account, farmer_id: str) -> Farmer:
    farmer = db.get(Farmer, farmer_id)
    if farmer is None or farmer.account_id != account.id:
        raise HTTPException(status_code=404, detail="Farmer profile not found")
    return farmer


def owned_crop(db: Session, account: Account, crop_id: str) -> FarmerCrop:
    crop = db.get(FarmerCrop, crop_id)
    if crop is None or crop.farmer.account_id != account.id:
        raise HTTPException(status_code=404, detail="Crop not found")
    return crop


def farmer_owned(db: Session, account: Account, farmer_id: str | None) -> bool:
    """True when this account owns the farmer profile."""
    if not farmer_id:
        return False
    farmer = db.get(Farmer, farmer_id)
    return farmer is not None and farmer.account_id == account.id


def owned_observation(db: Session, account: Account, observation_id: str) -> FolkObservation:
    obs = db.get(FolkObservation, observation_id)
    if obs is None or not farmer_owned(db, account, obs.farmer_id):
        raise HTTPException(status_code=404, detail="Observation not found")
    return obs
