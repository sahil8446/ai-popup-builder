"""Welcome and password reset email through Brevo's HTTPS API. The wording is fixed on purpose:
anyone can publish a popup, so popup text must never go into outgoing mail."""
import logging
import os

import httpx

from .config import settings
from .limits import allow

logger = logging.getLogger(__name__)


def public_url() -> str:
    return (settings.public_url or os.getenv("RENDER_EXTERNAL_URL", "")).rstrip("/")


def enabled() -> bool:
    return bool(settings.brevo_api_key and settings.sender_email and public_url())


def send_welcome(email: str, unsubscribe_path: str):
    _send(email, "You're subscribed",
          "Thanks for subscribing.\n\nIf this wasn't you, or you want to stop, "
          f"unsubscribe here:\n{public_url()}{unsubscribe_path}")


def send_reset(email: str, token: str):
    # The token goes after "#", so it is never sent to the web server or its logs.
    link = f"{settings.frontend_origin.rstrip('/')}/dashboard#reset={token}"
    _send(email, "Reset your password",
          f"Choose a new password here (the link works for 30 minutes):\n{link}\n\n"
          "If you didn't ask for this, ignore this email.")


def _send(email: str, subject: str, text: str):
    if not enabled() or not allow("mail:all", 100, 86400):  # daily cap
        return
    try:
        httpx.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={"api-key": settings.brevo_api_key},
            json={
                "sender": {"email": settings.sender_email, "name": "Popup Studio"},
                "to": [{"email": email}],
                "subject": subject,
                "textContent": text,
            },
            timeout=10,
        ).raise_for_status()
    except httpx.HTTPError as exc:
        status = getattr(getattr(exc, "response", None), "status_code", "")
        logger.warning("Email failed: %s %s", type(exc).__name__, status)