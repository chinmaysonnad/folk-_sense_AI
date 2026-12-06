"""Account endpoints: create account, sign in, one-time codes, session check,
sign out.

Credential handling has two providers:

* `local` - the built-in PBKDF2 store plus single-use email links.
* `supabase` - Supabase Auth. Email + password accounts confirm their address
  with a 6-digit code from the sign-up email; phone accounts sign in with a
  6-digit SMS code and no password. Enabled with `AUTH_PROVIDER=supabase`, or
  automatically once `SUPABASE_URL` and `SUPABASE_ANON_KEY` are set.

Either way the app keeps its own opaque bearer-token session, so every other
endpoint and all existing farm data work unchanged. Supabase owns the
credentials and sends the emails/SMS; the account row here stores the Supabase
user id and owns the farmer profiles.

Errors that the sign-in screen reacts to carry a machine-readable code:
`{"detail": {"code": "...", "message": "..."}}`.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..config import settings
from ..constants import zone_for_district
from ..database import get_db
from ..models import Account, AuthSession, Farmer
from ..schemas import (
    AccountLogin,
    AccountRegister,
    EmailCodeVerify,
    EmailRequest,
    PasswordResetConfirm,
    PhoneStart,
    PhoneVerify,
    TokenRequest,
)
from ..serializers import farmer_dict
from ..services import auth, email as email_service, supabase_auth
from .farmers import _generate_code

VERIFY_HOURS = 24
RESET_HOURS = 1
# Phone-only accounts still need a unique value in the email column.
PHONE_EMAIL_DOMAIN = "phone.folksense.invalid"

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _using_supabase() -> bool:
    return settings.supabase_auth_enabled


def _email_mode() -> str:
    return "code" if (settings.email_confirmation or "").strip().lower() == "code" else "link"


def _err(status: int, code: str, message: str, **extra) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message, **extra})


def _real_email(account: Account) -> str | None:
    email = account.email or ""
    return None if email.endswith("@" + PHONE_EMAIL_DOMAIN) else email


def _account_dict(account: Account) -> dict:
    email = _real_email(account)
    return {
        "id": account.id,
        "email": email,
        "phone": account.phone,
        "login_method": "email" if email else "phone",
        "name": account.name,
        "language": account.language,
        # Phone accounts prove their number with every sign-in code.
        "email_verified": bool(account.email_verified) or email is None,
        "email_verified_at": (
            account.email_verified_at.isoformat() if account.email_verified_at else None
        ),
        "created_at": account.created_at.isoformat() if account.created_at else None,
        "last_login_at": (
            account.last_login_at.isoformat() if account.last_login_at else None
        ),
        "auth_provider": "supabase" if _using_supabase() else "local",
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


def _signed_in(db: Session, account: Account) -> dict:
    token = auth.create_session(db, account)
    return {"token": token, "verification_required": False, **_session_payload(db, account)}


def _create_farmer(
    db: Session,
    account: Account,
    *,
    name: str,
    language: str,
    village: str = "",
    district: str = "",
    latitude: float | None = None,
    longitude: float | None = None,
    phone: str = "",
) -> Farmer:
    """Every account starts with its own farmer profile, so nothing is shared."""
    farmer = Farmer(
        account_id=account.id,
        farmer_code=_generate_code(db),
        name=name,
        language=language,
        village=village,
        district=district,
        region=zone_for_district(district),
        latitude=latitude,
        longitude=longitude,
        phone=phone,
        audio_consent=True,
    )
    db.add(farmer)
    db.commit()
    db.refresh(farmer)
    return farmer


# ------------------------------------------------------------ phone input --


def normalise_phone(raw: str) -> str:
    """Return an E.164 number (+919876543210). Ten bare digits are read as an
    Indian mobile number, since that is who the app is for."""
    value = re.sub(r"[\s\-().]", "", raw or "")
    if value.startswith("00"):
        value = "+" + value[2:]
    if value.startswith("+"):
        digits = value[1:]
    elif len(value) == 10:
        digits = "91" + value
    elif len(value) == 12 and value.startswith("91"):
        digits = value
    elif len(value) == 11 and value.startswith("0"):
        digits = "91" + value[1:]
    else:
        digits = ""
    if not digits.isdigit() or not 8 <= len(digits) <= 15:
        raise _err(
            400,
            "invalid_phone",
            "Enter a valid mobile number, for example 98765 43210 or +91 98765 43210.",
        )
    return "+" + digits


def _phone_from_remote(remote: dict) -> str:
    digits = re.sub(r"\D", "", str(remote.get("phone") or ""))
    return "+" + digits if digits else ""


# --------------------------------------------------------------- Supabase --


def _message_has(exc: supabase_auth.SupabaseAuthError, *needles: str) -> bool:
    text = (exc.message or "").lower()
    return any(n in text for n in needles)


def _http_from_supabase(exc: supabase_auth.SupabaseAuthError) -> HTTPException:
    """Turn a GoTrue error into the message the sign-in form shows."""
    code = (exc.code or "").lower()
    if code in {"invalid_credentials", "invalid_grant"} or _message_has(exc, "invalid login credentials"):
        return _err(401, "invalid_credentials", "Email or password is incorrect.")
    if code in {"user_already_exists", "email_exists", "phone_exists"} or _message_has(
        exc, "already registered", "already been registered"
    ):
        return _err(409, "account_exists", "An account already exists. Sign in instead.")
    if code in {"email_not_confirmed", "email_not_verified"} or _message_has(exc, "email not confirmed"):
        return _err(
            403,
            "email_not_verified",
            "Confirm your email address first. Enter the code we emailed you.",
        )
    if code in {"otp_expired", "otp_invalid"} or _message_has(
        exc, "token has expired", "invalid token", "otp has expired"
    ):
        return _err(
            400,
            "invalid_code",
            "That code is wrong or has expired. Check the digits, or send a new code.",
        )
    if code == "email_address_not_authorized" or _message_has(exc, "not authorized"):
        return _err(
            400,
            "email_not_deliverable",
            "Supabase cannot email this address yet. The project still uses Supabase's "
            "built-in mail service, which only delivers to members of your Supabase team. "
            "Set up custom SMTP in Supabase (Authentication -> Emails -> SMTP settings).",
        )
    if code == "sms_send_failed" or _message_has(exc, "sending confirmation otp to provider"):
        return _err(
            503,
            "sms_failed",
            "We couldn't send the SMS right now. The SMS service rejected the request; "
            "try again later. (Administrator: check the Twilio credentials in Supabase "
            "-> Authentication -> Sign In / Providers -> Phone.)",
        )
    if code == "phone_provider_disabled" or _message_has(
        exc, "phone signups are disabled", "unsupported phone provider", "phone provider", "sms provider"
    ):
        return _err(
            503,
            "phone_disabled",
            "Phone sign-in is not switched on yet. In Supabase, enable Authentication -> "
            "Sign In / Providers -> Phone and connect an SMS provider such as Twilio.",
        )
    if code == "weak_password" or _message_has(exc, "password should"):
        return _err(400, "weak_password", exc.message or "Choose a stronger password.")
    if code == "validation_failed" and _message_has(exc, "phone"):
        return _err(400, "invalid_phone", "Enter a valid mobile number with its country code.")
    if exc.status == 429 or "rate_limit" in code:
        return _err(
            429,
            "rate_limited",
            "Too many codes or attempts in a short time. Wait a minute, then try again.",
        )
    if _message_has(exc, "api key"):
        # A wrong or deactivated project key looks like a normal auth failure
        # otherwise, which is confusing on first setup.
        return _err(
            503,
            "bad_api_key",
            "Supabase rejected the API key in backend/.env. Copy the publishable "
            "(or anon) key from Project Settings -> API keys into SUPABASE_ANON_KEY.",
        )
    if exc.status == 503:
        return _err(503, "unavailable", exc.message)
    return _err(400, code or "auth_failed", exc.message or "Authentication failed. Try again.")


def _supabase_user(data: dict) -> dict:
    user = data.get("user")
    if isinstance(user, dict):
        return user
    if data.get("id"):
        return data
    return {}


def _mark_verified(db: Session, account: Account) -> None:
    if not account.email_verified:
        account.email_verified = True
        account.email_verified_at = datetime.now(timezone.utc)


def _ensure_account(
    db: Session,
    remote: dict,
    *,
    name: str = "",
    language: str = "en",
    village: str = "",
    district: str = "",
    latitude: float | None = None,
    longitude: float | None = None,
) -> Account:
    """Find (or create) the local account for a Supabase user.

    Lookup order: Supabase id, email, phone. A Supabase user with no local row
    yet (a new device, a fresh database, or a user made in the dashboard) gets
    an account and a starting farmer profile, so signing in always works.
    """
    user_id = str(remote.get("id") or "")
    email = auth.normalise_email(str(remote.get("email") or ""))
    phone = _phone_from_remote(remote)

    account = None
    if user_id:
        account = db.scalar(select(Account).where(Account.supabase_user_id == user_id))
    if account is None and email:
        account = db.scalar(select(Account).where(Account.email == email))
    if account is None and phone:
        account = db.scalar(select(Account).where(Account.phone == phone))

    metadata = remote.get("user_metadata") if isinstance(remote.get("user_metadata"), dict) else {}
    if account is None:
        display = (
            name.strip()
            or str(metadata.get("name") or "").strip()
            or (email.split("@")[0][:120] if email else "")
            or "Farmer"
        )
        account = Account(
            email=email or f"{phone.lstrip('+')}@{PHONE_EMAIL_DOMAIN}",
            password_hash="",
            name=display,
            language=language or "en",
            phone=phone or None,
            supabase_user_id=user_id or None,
        )
        db.add(account)
        db.flush()
        db.commit()
        _create_farmer(
            db,
            account,
            name=display,
            language=language or "en",
            village=village.strip(),
            district=district.strip(),
            latitude=latitude,
            longitude=longitude,
            phone=phone,
        )
    else:
        if user_id and not account.supabase_user_id:
            account.supabase_user_id = user_id
        if phone and not account.phone:
            account.phone = phone
    if email and remote.get("email_confirmed_at"):
        _mark_verified(db, account)
    db.commit()
    return account


def _supabase_register(payload: AccountRegister, db: Session) -> dict:
    email = auth.validate_email(payload.email)
    auth.validate_password(payload.password)
    name = payload.name.strip()
    if len(name) < 2:
        raise _err(400, "invalid_name", "Enter your name.")

    try:
        data = supabase_auth.sign_up(email, payload.password, name)
    except supabase_auth.SupabaseAuthError as exc:
        raise _http_from_supabase(exc) from exc

    remote = _supabase_user(data)
    # With email confirmation on, GoTrue answers a sign-up for an already
    # confirmed address with a placeholder user that has no identities.
    identities = remote.get("identities")
    if isinstance(identities, list) and not identities:
        raise _err(
            409,
            "account_exists",
            f"An account with {email} already exists. Sign in instead.",
        )

    account = _ensure_account(
        db,
        remote,
        name=name,
        language=payload.language,
        village=payload.village,
        district=payload.district,
        latitude=payload.latitude,
        longitude=payload.longitude,
    )

    if data.get("access_token") or remote.get("email_confirmed_at"):
        # Email confirmation is switched off in Supabase: signed in at once.
        _mark_verified(db, account)
        db.commit()
        return _signed_in(db, account)

    return {
        "verification_required": True,
        "channel": "email",
        "email": email,
        "email_mode": _email_mode(),
        "message": (
            f"We emailed a 6-digit code to {email}. Enter it to finish creating your account."
            if _email_mode() == "code"
            else f"We sent a confirmation link to {email}. Open it on this device to finish creating your account."
        ),
    }


def _supabase_login(payload: AccountLogin, db: Session) -> dict:
    email = auth.validate_email(payload.email)
    try:
        data = supabase_auth.sign_in(email, payload.password)
    except supabase_auth.SupabaseAuthError as exc:
        mapped = _http_from_supabase(exc)
        code = mapped.detail.get("code") if isinstance(mapped.detail, dict) else ""
        if code == "email_not_verified":
            # Right password, unconfirmed address: send a fresh code and let
            # the screen ask for it.
            try:
                supabase_auth.resend_confirmation(email)
            except supabase_auth.SupabaseAuthError:
                pass
            raise _err(
                403,
                "email_not_verified",
                f"Your email isn't verified yet. We sent a new "
                f"{'6-digit code' if _email_mode() == 'code' else 'confirmation link'} to {email}.",
                email=email,
            ) from exc
        if code == "invalid_credentials":
            raise _credentials_error(db, email) from exc
        raise mapped from exc

    remote = _supabase_user(data)
    account = _ensure_account(db, remote)
    return _signed_in(db, account)


def _credentials_error(db: Session, email: str) -> HTTPException:
    """Say whether the email is unknown or the password is wrong."""
    status = supabase_auth.account_status(email)
    if status is None:
        # The lookup function is not installed in Supabase; the local table
        # is the next best source.
        status = "confirmed" if db.scalar(select(Account.id).where(Account.email == email)) else None
    if status == "none":
        return _err(
            404,
            "no_account",
            f"There is no account for {email}. Please sign up first.",
            email=email,
        )
    if status in {"confirmed", "unconfirmed"}:
        return _err(
            401,
            "wrong_password",
            "Incorrect password. Try again, or use “Forgot your password?”.",
        )
    return _err(
        401,
        "invalid_credentials",
        "Email or password is incorrect. New to FolkSense? Create an account first.",
    )


def _supabase_resend(payload: EmailRequest, db: Session) -> dict:
    email = auth.normalise_email(payload.email)
    try:
        supabase_auth.resend_confirmation(email)
    except supabase_auth.SupabaseAuthError as exc:
        if exc.status == 429:
            return {
                "sent": False,
                "mode": "supabase",
                "email_verified": False,
                "message": "A code was sent recently. Wait a minute before asking for another.",
            }
        if exc.status == 400 and _message_has(exc, "already"):
            return {
                "sent": False,
                "mode": "supabase",
                "email_verified": True,
                "message": "This email address is already confirmed. Sign in.",
            }
        raise _http_from_supabase(exc) from exc
    return {
        "sent": True,
        "mode": "supabase",
        "email_verified": False,
        "message": (
            f"We sent a new 6-digit code to {email}."
            if _email_mode() == "code"
            else f"We sent a new confirmation link to {email}."
        ),
    }


def _supabase_confirm_email(payload: TokenRequest, db: Session) -> dict:
    """The link variant: Supabase redirects back with an access token."""
    try:
        remote = supabase_auth.user(payload.token)
    except supabase_auth.SupabaseAuthError as exc:
        raise HTTPException(
            status_code=400,
            detail="This verification link is invalid, already used or has expired.",
        ) from exc

    email = auth.normalise_email(str(remote.get("email") or ""))
    if not remote.get("email_confirmed_at"):
        return {"verified": False, "email": email}
    account = _ensure_account(db, remote)
    # The link proves control of the inbox, so it also signs the user in.
    return {"verified": True, "email": email, **_signed_in(db, account)}


def _supabase_request_reset(payload: EmailRequest) -> dict:
    email = auth.normalise_email(payload.email)
    generic = (
        "If that email has an account, a password reset link has been sent. "
        "The link works once and expires in 1 hour."
    )
    try:
        supabase_auth.recover(email)
    except supabase_auth.SupabaseAuthError as exc:
        if exc.status == 429:
            return {
                "sent": False,
                "mode": "supabase",
                "message": "A reset email was sent recently. Wait a minute before asking for another.",
            }
        raise _http_from_supabase(exc) from exc
    return {"sent": True, "mode": "supabase", "message": generic}


def _supabase_confirm_reset(payload: PasswordResetConfirm, db: Session) -> dict:
    auth.validate_password(payload.password)
    try:
        remote = supabase_auth.update_password(payload.token, payload.password)
    except supabase_auth.SupabaseAuthError as exc:
        raise HTTPException(
            status_code=400,
            detail="This reset link is invalid, already used or has expired. Request a new one.",
        ) from exc

    account = _ensure_account(db, remote)
    # Setting a new password signs out every device that used the account.
    db.execute(delete(AuthSession).where(AuthSession.account_id == account.id))
    _mark_verified(db, account)
    db.commit()
    return {
        "reset": True,
        "email": _real_email(account),
        "signed_out_everywhere": True,
        "message": "Password updated. Sign in with the new password.",
    }


# ---------------------------------------------------------------- routes --


@router.get("/config")
def auth_config() -> dict:
    """What the sign-in screen can offer."""
    phone = False
    if _using_supabase():
        try:
            external = supabase_auth.public_settings().get("external") or {}
            phone = bool(external.get("phone"))
        except supabase_auth.SupabaseAuthError:
            phone = False
    return {
        "provider": "supabase" if _using_supabase() else "local",
        "email_codes": _using_supabase() and _email_mode() == "code",
        "email_mode": _email_mode() if _using_supabase() else "link",
        "phone": phone,
    }


@router.post("/register", status_code=201)
def register(payload: AccountRegister, db: Session = Depends(get_db)) -> dict:
    if _using_supabase():
        return _supabase_register(payload, db)

    email = auth.validate_email(payload.email)
    password = auth.validate_password(payload.password)
    name = payload.name.strip()
    if len(name) < 2:
        raise _err(400, "invalid_name", "Enter your name.")

    if db.scalar(select(Account.id).where(Account.email == email)):
        raise _err(
            409,
            "account_exists",
            f"An account with {email} already exists. Sign in instead.",
        )

    account = Account(
        email=email,
        password_hash=auth.hash_password(password),
        name=name,
        language=payload.language,
    )
    db.add(account)
    db.flush()

    farmer = _create_farmer(
        db,
        account,
        name=name,
        language=payload.language,
        village=payload.village.strip(),
        district=payload.district.strip(),
        latitude=payload.latitude,
        longitude=payload.longitude,
    )
    db.refresh(account)

    token = auth.create_session(db, account)
    return {
        "token": token,
        "verification": _send_verification(db, account),
        **_session_payload(db, account, farmer),
    }


@router.post("/login")
def login(payload: AccountLogin, db: Session = Depends(get_db)) -> dict:
    if _using_supabase():
        return _supabase_login(payload, db)

    email = auth.validate_email(payload.email)
    account = db.scalar(select(Account).where(Account.email == email))
    if account is None:
        raise _err(
            404, "no_account", f"There is no account for {email}. Please sign up first.", email=email
        )
    if not auth.verify_password(payload.password, account.password_hash):
        raise _err(
            401,
            "wrong_password",
            "Incorrect password. Try again, or use “Forgot your password?”.",
        )
    token = auth.create_session(db, account)
    return {
        "token": token,
        "verification_required": not bool(account.email_verified),
        **_session_payload(db, account),
    }


@router.post("/email/verify")
def verify_email_code(payload: EmailCodeVerify, db: Session = Depends(get_db)) -> dict:
    """Finish sign-up (or an unverified sign-in) with the emailed 6-digit code."""
    if not _using_supabase():
        raise _err(400, "codes_unavailable", "Email codes need Supabase Auth. Open the emailed link instead.")
    email = auth.validate_email(payload.email)
    code = re.sub(r"\D", "", payload.code)
    if not 4 <= len(code) <= 10:
        raise _err(400, "invalid_code", "Enter the 6-digit code from the email.")
    try:
        data = supabase_auth.verify_email_code(email, code)
    except supabase_auth.SupabaseAuthError as exc:
        raise _http_from_supabase(exc) from exc
    remote = _supabase_user(data)
    if not remote:
        raise _err(400, "invalid_code", "That code is wrong or has expired. Send a new code.")
    account = _ensure_account(db, remote)
    _mark_verified(db, account)
    db.commit()
    return _signed_in(db, account)


@router.post("/phone/start")
def phone_start(payload: PhoneStart) -> dict:
    """Text a sign-in code. Sign-in only reaches registered numbers; sign-up
    to an already registered number quietly becomes a sign-in."""
    if not _using_supabase():
        raise _err(503, "phone_disabled", "Phone sign-in needs Supabase Auth to be configured.")
    phone = normalise_phone(payload.phone)
    if not auth_config()["phone"]:
        raise _err(
            503,
            "phone_disabled",
            "Phone sign-in is not switched on yet. In Supabase, enable Authentication -> "
            "Sign In / Providers -> Phone and connect an SMS provider such as Twilio.",
        )

    try:
        supabase_auth.send_phone_code(phone, create_user=False)
        existing = True
    except supabase_auth.SupabaseAuthError as exc:
        mapped = _http_from_supabase(exc)
        code = mapped.detail.get("code") if isinstance(mapped.detail, dict) else ""
        unknown = code in {"otp_disabled", "user_not_found"} or _message_has(
            exc, "signups not allowed", "user not found"
        )
        if not unknown:
            raise mapped from exc
        existing = False

    if existing:
        return {
            "sent": True,
            "phone": phone,
            "mode": "login",
            "existing": True,
            "message": (
                f"This number already has an account, so we texted a sign-in code to {phone}."
                if payload.mode == "register"
                else f"We texted a 6-digit code to {phone}."
            ),
        }

    if payload.mode == "login":
        raise _err(
            404,
            "no_account",
            f"There is no account for {phone}. Please sign up first.",
            phone=phone,
        )

    name = payload.name.strip()
    if len(name) < 2:
        raise _err(400, "invalid_name", "Enter your name.")
    try:
        supabase_auth.send_phone_code(phone, create_user=True, data={"name": name})
    except supabase_auth.SupabaseAuthError as exc:
        raise _http_from_supabase(exc) from exc
    return {
        "sent": True,
        "phone": phone,
        "mode": "register",
        "existing": False,
        "message": f"We texted a 6-digit code to {phone}. Enter it to create your account.",
    }


@router.post("/phone/verify")
def phone_verify(payload: PhoneVerify, db: Session = Depends(get_db)) -> dict:
    if not _using_supabase():
        raise _err(503, "phone_disabled", "Phone sign-in needs Supabase Auth to be configured.")
    phone = normalise_phone(payload.phone)
    code = re.sub(r"\D", "", payload.code)
    if not 4 <= len(code) <= 10:
        raise _err(400, "invalid_code", "Enter the 6-digit code from the SMS.")
    try:
        data = supabase_auth.verify_phone_code(phone, code)
    except supabase_auth.SupabaseAuthError as exc:
        raise _http_from_supabase(exc) from exc
    remote = _supabase_user(data)
    if not remote:
        raise _err(400, "invalid_code", "That code is wrong or has expired. Send a new code.")
    account = _ensure_account(
        db,
        remote,
        name=payload.name,
        language=payload.language,
        village=payload.village,
        district=payload.district,
    )
    return _signed_in(db, account)


@router.get("/me")
def me(
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    return _session_payload(db, account)


@router.post("/verify-email/request")
def request_verification(payload: EmailRequest, db: Session = Depends(get_db)) -> dict:
    """Send (or resend) the verification code / link for an unverified account."""
    if _using_supabase():
        return _supabase_resend(payload, db)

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
    if _using_supabase():
        return _supabase_confirm_email(payload, db)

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
    if _using_supabase():
        return _supabase_request_reset(payload)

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
    if _using_supabase():
        return _supabase_confirm_reset(payload, db)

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
