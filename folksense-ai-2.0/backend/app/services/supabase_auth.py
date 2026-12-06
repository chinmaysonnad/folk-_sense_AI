"""Minimal Supabase Auth (GoTrue) client.

Only the calls this app needs are wrapped: sign up, sign in, one-time codes
(email and SMS), resend the confirmation, read the user behind an access token,
set a new password and start a recovery. Emails and SMS are sent by Supabase,
so this module never handles mail or SMS itself.

The public API key (the "publishable" `sb_publishable_...` key, or the older
`anon` JWT) is read from the environment and sent as the `apikey` header. It is
public by design and no secret/service-role key is needed for any of these
calls.
"""

from __future__ import annotations

import logging
import time

import httpx

from ..config import settings

logger = logging.getLogger("folksense.supabase")

# GoTrue's public settings change rarely; avoid a round trip per page load.
_SETTINGS_TTL = 60.0
_settings_cache: tuple[float, dict] | None = None


class SupabaseAuthError(Exception):
    """Raised for transport errors and for non-2xx GoTrue responses."""

    def __init__(self, status: int, message: str, code: str = "") -> None:
        super().__init__(message)
        self.status = status
        self.message = message
        self.code = code


def _base() -> tuple[str, str]:
    url = (settings.supabase_url or "").strip().rstrip("/")
    key = (settings.supabase_anon_key or "").strip()
    if not url or not key:
        raise SupabaseAuthError(
            503, "Supabase Auth is not configured. Set SUPABASE_URL and SUPABASE_ANON_KEY."
        )
    return url, key


def _call(
    method: str,
    path: str,
    payload: dict | None = None,
    access_token: str | None = None,
    *,
    api: str = "auth/v1",
) -> dict | list | str:
    url, key = _base()
    # Only the `apikey` header carries the project key. Publishable keys are
    # opaque strings rather than JWTs, so they cannot be used as a bearer token;
    # Authorization is reserved for a signed-in user's access token.
    headers = {"apikey": key, "Content-Type": "application/json"}
    if access_token:
        headers["Authorization"] = f"Bearer {access_token}"
    try:
        with httpx.Client(timeout=15.0) as client:
            response = client.request(
                method, f"{url}/{api}{path}", json=payload, headers=headers
            )
    except httpx.HTTPError as exc:
        logger.warning("Supabase request to %s failed: %s", path, exc)
        raise SupabaseAuthError(
            503, "Could not reach the authentication service. Try again."
        ) from exc

    data: dict | list | str = {}
    if response.content:
        try:
            data = response.json()
        except ValueError:
            data = {}

    if response.status_code >= 400:
        body = data if isinstance(data, dict) else {}
        code = str(body.get("error_code") or body.get("code") or "")
        message = str(
            body.get("msg")
            or body.get("error_description")
            or body.get("message")
            or body.get("error")
            or ""
        )
        logger.info("Supabase %s %s -> %s %s %s", method, path, response.status_code, code, message)
        raise SupabaseAuthError(response.status_code, message or "Authentication failed.", code)
    return data


def _auth(method: str, path: str, payload: dict | None = None, access_token: str | None = None) -> dict:
    data = _call(method, path, payload, access_token)
    return data if isinstance(data, dict) else {}


def _app_url() -> str:
    """Where Supabase sends the user after they open a confirmation link."""
    return (settings.public_app_url or "http://localhost:3000").rstrip("/") + "/"


# ------------------------------------------------------------------ email --


def sign_up(email: str, password: str, name: str) -> dict:
    return _auth(
        "POST",
        "/signup",
        {
            "email": email,
            "password": password,
            "data": {"name": name},
            "redirect_to": _app_url(),
        },
    )


def sign_in(email: str, password: str) -> dict:
    return _auth("POST", "/token?grant_type=password", {"email": email, "password": password})


def resend_confirmation(email: str) -> dict:
    return _auth("POST", "/resend", {"type": "signup", "email": email, "redirect_to": _app_url()})


def verify_email_code(email: str, code: str) -> dict:
    """Check the 6-digit code from the sign-up email.

    GoTrue accepts `email` for every email OTP; older projects still label the
    sign-up confirmation `signup`, so fall back to that before giving up.
    """
    last: SupabaseAuthError | None = None
    for kind in ("email", "signup"):
        try:
            return _auth("POST", "/verify", {"type": kind, "email": email, "token": code})
        except SupabaseAuthError as exc:
            last = exc
            if exc.status >= 500 or exc.status == 429:
                break
    assert last is not None
    raise last


def recover(email: str) -> dict:
    return _auth("POST", "/recover", {"email": email, "redirect_to": _app_url()})


def user(access_token: str) -> dict:
    return _auth("GET", "/user", access_token=access_token)


def update_password(access_token: str, password: str) -> dict:
    return _auth("PUT", "/user", {"password": password}, access_token=access_token)


# ------------------------------------------------------------------ phone --


def send_phone_code(phone: str, *, create_user: bool, data: dict | None = None) -> dict:
    """Text a one-time code. With create_user=False an unknown number fails."""
    payload: dict = {"phone": phone, "create_user": create_user, "channel": "sms"}
    if data:
        payload["data"] = data
    return _auth("POST", "/otp", payload)


def verify_phone_code(phone: str, code: str) -> dict:
    return _auth("POST", "/verify", {"type": "sms", "phone": phone, "token": code})


# --------------------------------------------------------------- lookups --


def public_settings() -> dict:
    """GoTrue's public settings: which providers are switched on."""
    global _settings_cache
    now = time.monotonic()
    if _settings_cache and now - _settings_cache[0] < _SETTINGS_TTL:
        return _settings_cache[1]
    data = _auth("GET", "/settings")
    _settings_cache = (now, data)
    return data


def account_status(email: str) -> str | None:
    """'none', 'unconfirmed' or 'confirmed' for an email, via the
    `folksense_account_status` database function (see
    backend/supabase/account_status.sql). Returns None when that function has
    not been installed, so callers can fall back to a softer message."""
    try:
        data = _call(
            "POST",
            "/rpc/folksense_account_status",
            {"p_email": email},
            api="rest/v1",
        )
    except SupabaseAuthError as exc:
        if exc.status in (401, 403, 404) or exc.code.startswith("PGRST") or exc.code == "42883":
            return None
        logger.warning("account lookup failed: %s", exc.message)
        return None
    if isinstance(data, str) and data in {"none", "unconfirmed", "confirmed"}:
        return data
    return None
