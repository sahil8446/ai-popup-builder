"""Welcome email through Brevo's HTTPS API. The wording is fixed on purpose:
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
    if not enabled() or not allow("mail:all", 100, 86400):  # daily cap
        return
    try:
        httpx.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={"api-key": settings.brevo_api_key},
            json={
                "sender": {"email": settings.sender_email, "name": "Popup Studio"},
                "to": [{"email": email}],
                "subject": "You're subscribed",
                "textContent": "Thanks for subscribing.\n\nIf this wasn't you, or you "
                f"want to stop, unsubscribe here:\n{public_url()}{unsubscribe_path}",
            },
            timeout=10,
        ).raise_for_status()
    except httpx.HTTPError as exc:
        status = getattr(getattr(exc, "response", None), "status_code", "")
        logger.warning("Welcome email failed: %s %s", type(exc).__name__, status)