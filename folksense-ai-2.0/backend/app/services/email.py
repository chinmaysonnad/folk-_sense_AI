"""Outbound email (account verification and password reset links).

Two delivery modes:

* `console` (default) - the message is written to the server log. In local
  development the API also returns the link so the flow can be completed
  without a mail account.
* `smtp` - a real SMTP relay (any provider). Set SMTP_HOST, SMTP_USER,
  SMTP_PASSWORD and EMAIL_FROM in backend/.env.

Nothing here decides whether an account exists; the auth router always answers
the same way so the endpoints cannot be used to probe for registered emails.
"""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from ..config import settings

logger = logging.getLogger("folksense.email")


def delivery_mode() -> str:
    return "smtp" if settings.smtp_host else "console"


def link_for(kind: str, token: str) -> str:
    """`kind` is \"verify\" or \"reset\"; the SPA reads it from the query string."""
    base = (settings.public_app_url or "http://localhost:3000").rstrip("/")
    return f"{base}/?{kind}={token}"


def send_email(to: str, subject: str, body: str) -> dict:
    """Send one plain-text email. Returns delivery metadata, never raises."""
    mode = delivery_mode()
    if mode == "console":
        logger.info("EMAIL to %s | %s\n%s", to, subject, body)
        return {"mode": "console", "sent": True}

    message = EmailMessage()
    message["From"] = settings.email_from or settings.smtp_user
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)

    try:
        if settings.smtp_port == 465:
            with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
                if settings.smtp_user:
                    smtp.login(settings.smtp_user, settings.smtp_password)
                smtp.send_message(message)
        else:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
                smtp.ehlo()
                if settings.smtp_starttls:
                    smtp.starttls()
                    smtp.ehlo()
                if settings.smtp_user:
                    smtp.login(settings.smtp_user, settings.smtp_password)
                smtp.send_message(message)
    except Exception as exc:  # noqa: BLE001 - a mail failure must not break sign-up
        logger.warning("SMTP delivery to %s failed: %s", to, exc)
        return {"mode": "smtp", "sent": False, "error": str(exc)[:200]}

    return {"mode": "smtp", "sent": True}


def verification_email(name: str, link: str) -> tuple[str, str]:
    subject = "Verify your FolkSense AI email"
    body = (
        f"Hello {name or 'farmer'},\n\n"
        "Confirm your email address for FolkSense AI by opening this link:\n\n"
        f"{link}\n\n"
        "The link works once and expires in 24 hours. If you did not create this "
        "account you can ignore this message.\n"
    )
    return subject, body


def password_reset_email(name: str, link: str) -> tuple[str, str]:
    subject = "Reset your FolkSense AI password"
    body = (
        f"Hello {name or 'farmer'},\n\n"
        "Someone asked to reset the password for this FolkSense AI account. To choose a "
        "new password, open this link:\n\n"
        f"{link}\n\n"
        "The link works once and expires in 1 hour. Setting a new password signs out every "
        "device. If this was not you, no change was made and you can ignore this message.\n"
    )
    return subject, body
