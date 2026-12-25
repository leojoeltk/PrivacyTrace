"""Optional SMTP email delivery for account recovery.

If SMTP_HOST is not configured, reset tokens are NEVER returned in HTTP responses.
In development mode only, the reset URL is written to the backend server log so a local
developer can complete a reset without an external mail server.
"""
from __future__ import annotations

from email.message import EmailMessage
import logging
import smtplib

from app.core.config import get_settings

logger = logging.getLogger("privacytrace.email")


def send_password_reset_email(recipient_email: str, reset_url: str, expire_minutes: int) -> bool:
    """Send a password reset email via configured SMTP. Returns True if sent via SMTP."""
    settings = get_settings()
    if not settings.smtp_host.strip():
        if settings.app_env.lower() == "development":
            logger.warning(
                "SMTP_HOST not configured (development mode). Local password reset link: %s",
                reset_url,
            )
        else:
            logger.warning("SMTP_HOST not configured; password reset email was not delivered.")
        return False

    msg = EmailMessage()
    msg["Subject"] = "PRIVACYTRACE — Password Reset Request"
    msg["From"] = settings.smtp_from_email
    msg["To"] = recipient_email
    msg.set_content(
        "A password reset was requested for your PRIVACYTRACE account.\n\n"
        f"Use this single-use link within {expire_minutes} minutes:\n"
        f"{reset_url}\n\n"
        "If you did not request this, you can safely ignore this message."
    )

    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
            if settings.smtp_use_tls:
                smtp.starttls()
            if settings.smtp_username and settings.smtp_password:
                smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(msg)
        return True
    except Exception as exc:
        logger.error("Failed to send password reset email: %s", type(exc).__name__)
        return False
