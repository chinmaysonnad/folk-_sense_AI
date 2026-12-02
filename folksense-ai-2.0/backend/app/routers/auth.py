"""Account endpoints: create account, sign in, session check, sign out."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..constants import zone_for_district
from ..database import get_db
from ..models import Account, AuthSession, Farmer
from ..schemas import (
    AccountLogin,
    AccountRegister,
    EmailRequest,
    PasswordResetConfirm,
    TokenRequest,
)
from ..serializers import farmer_dict
from ..services import auth, email as email_service
from .farmers import _generate_code

VERIFY_HOURS = 24
RESET_HOURS = 1

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _account_dict(account: Account) -> dict:
    return {
        "id": account.id,
        "email": account.email,
        "name": account.name,
        "language": account.language,
        "email_verified": bool(account.email_verified),
        "email_verified_at": (
            account.email_verified_at.isoformat() if account.email_verified_at else None
        ),
        "created_at": account.created_at.isoformat() if account.created_at else None,
        "last_login_at": (
            account.last_login_at.isoformat() if account.last_login_at else None
        ),
    }


def _delivery_payload(result: dict, link: str, message: str) -> dict:
    payload = {
        "sent": bool(result.get("sent")),
        "mode": result.get("mode") or email_service.delivery_mode(),
        "message": message,
    }
    if not payload["sent"]:
        payload["message"] = (
            "The email could not be sent. Try again later, or check the server log."
        )
    if settings.expose_auth_links and payload["mode"] == "console" and link:
        payload["link"] = link
        payload["dev_note"] = (
            "Local console mail mode: open this link to finish the step. "
            "Set EXPOSE_AUTH_LINKS=0 on a shared deployment."
        )
    return payload


def _send_verification(db: Session, account: Account) -> dict:
    token = auth.issue_token(db, account, auth.PURPOSE_VERIFY, VERIFY_HOURS)
    link = email_service.link_for("verify", token)
    subject, body = email_service.verification_email(account.name, link)
    result = email_service.send_email(account.email, subject, body)
    return _delivery_payload(
        result,
        link,
        "Verification email sent. Open the link to confirm your address.",
    )


def _session_payload(db: Session, account: Account, farmer: Farmer | None = None) -> dict:
    farmers = db.scalars(
        select(Farmer).where(Farmer.account_id == account.id).order_by(Farmer.created_at)
    ).all()
    return {
        "account": _account_dict(account),
        "farmer": farmer_dict(farmer) if farmer else (farmer_dict(farmers[0]) if farmers else None),
        "farmers": [farmer_dict(f) for f in farmers],
    }


@router.post("/register", status_code=201)
def register(payload: AccountRegister, db: Session = Depends(get_db)) -> dict:
    email = auth.validate_email(payload.email)
    password = auth.validate_password(payload.password)
    name = payload.name.strip()
    if len(name) < 2:
        raise HTTPException(status_code=400, detail="Enter your name.")

    if db.scalar(select(Account.id).where(Account.email == email)):
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists. Sign in instead.",
        )

    account = Account(
        email=email,
        password_hash=auth.hash_password(password),
        name=name,
        language=payload.language,
    )
    db.add(account)
    db.flush()

    # Every account starts with its own farmer profile, so nothing is shared.
    farmer = Farmer(
        account_id=account.id,
        farmer_code=_generate_code(db),
        name=name,
        language=payload.language,
        village=payload.village.strip(),
        district=payload.district.strip(),
        region=zone_for_district(payload.district),
        latitude=payload.latitude,
        longitude=payload.longitude,
        audio_consent=True,
    )
    db.add(farmer)
    db.commit()
    db.refresh(account)
    db.refresh(farmer)

    token = auth.create_session(db, account)
    return {
        "token": token,
        "verification": _send_verification(db, account),
        **_session_payload(db, account, farmer),
    }


@router.post("/login")
def login(payload: AccountLogin, db: Session = Depends(get_db)) -> dict:
    email = auth.normalise_email(payload.email)
    account = db.scalar(select(Account).where(Account.email == email))
    if account is None or not auth.verify_password(payload.password, account.password_hash):
        # Same message for unknown email and wrong password.
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")
    token = auth.create_session(db, account)
    return {
        "token": token,
        "verification_required": not bool(account.email_verified),
        **_session_payload(db, account),
    }


@router.get("/me")
def me(
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    return _session_payload(db, account)


@router.post("/verify-email/request")
def request_verification(payload: EmailRequest, db: Session = Depends(get_db)) -> dict:
    """Send (or resend) the verification link for an unverified account."""
    account = db.scalar(
        select(Account).where(Account.email == auth.normalise_email(payload.email))
    )
    if account is None:
        return {
            "sent": True,
            "mode": email_service.delivery_mode(),
            "message": "If that email has an account, a verification link has been sent.",
        }
    if account.email_verified:
        return {
            "sent": False,
            "mode": email_service.delivery_mode(),
            "email_verified": True,
            "message": "This email address is already verified.",
        }
    return {**_send_verification(db, account), "email_verified": False}


@router.post("/verify-email/confirm")
def confirm_verification(payload: TokenRequest, db: Session = Depends(get_db)) -> dict:
    account = auth.token_account(db, payload.token, auth.PURPOSE_VERIFY)
    if account is None:
        raise HTTPException(
            status_code=400,
            detail="This verification link is invalid, already used or has expired.",
        )
    auth.mark_email_verified(db, account)
    return {"verified": True, "email": account.email}


@router.post("/password-reset/request")
def request_password_reset(payload: EmailRequest, db: Session = Depends(get_db)) -> dict:
    """Always answers the same way, so registered emails cannot be probed here."""
    account = db.scalar(
        select(Account).where(Account.email == auth.normalise_email(payload.email))
    )
    generic = (
        "If that email has an account, a password reset link has been sent. "
        "The link works once and expires in 1 hour."
    )
    if account is None:
        return {"sent": True, "mode": email_service.delivery_mode(), "message": generic}

    token = auth.issue_token(db, account, auth.PURPOSE_RESET, RESET_HOURS)
    link = email_service.link_for("reset", token)
    subject, body = email_service.password_reset_email(account.name, link)
    result = email_service.send_email(account.email, subject, body)
    return _delivery_payload(result, link, generic)


@router.post("/password-reset/confirm")
def confirm_password_reset(
    payload: PasswordResetConfirm, db: Session = Depends(get_db)
) -> dict:
    auth.validate_password(payload.password)
    account = auth.token_account(db, payload.token, auth.PURPOSE_RESET)
    if account is None:
        raise HTTPException(
            status_code=400,
            detail="This reset link is invalid, already used or has expired. Request a new one.",
        )
    auth.set_password(db, account, payload.password)
    if not account.email_verified:
        # Opening the emailed link proves control of the inbox.
        auth.mark_email_verified(db, account)
    return {
        "reset": True,
        "email": account.email,
        "signed_out_everywhere": True,
        "message": "Password updated. Sign in with the new password.",
    }


@router.post("/logout")
def logout(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> dict:
    if authorization and authorization.lower().startswith("bearer "):
        session = db.get(AuthSession, authorization[7:].strip())
        if session is not None:
            db.delete(session)
            db.commit()
    return {"signed_out": True}
