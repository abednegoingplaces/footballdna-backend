"""Sending email over SMTP (e.g. Gmail with an app password).

If SMTP isn't configured, emails are skipped and logged instead, so the app
still runs in development.
"""
import logging
import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import settings

log = logging.getLogger("uvicorn.error")


def send_email(to: str, subject: str, text: str, html: str | None = None) -> bool:
    if not settings.email_enabled:
        log.warning("Email not configured; skipped %r to %s", subject, to)
        return False
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"FootballDNA <{settings.MAIL_FROM or settings.SMTP_USERNAME}>"
    msg["To"] = to
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=20) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            smtp.send_message(msg)
        return True
    except Exception as exc:  # never break the request because email failed
        log.error("Sending %r to %s failed: %s", subject, to, exc)
        return False
