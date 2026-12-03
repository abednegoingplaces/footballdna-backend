"""Sending email: Brevo's HTTPS API when BREVO_API_KEY is set, otherwise SMTP.

If SMTP isn't configured, emails are skipped and logged instead, so the app
still runs in development.
"""
import logging
import smtplib

import httpx
import ssl
from email.message import EmailMessage

from app.core.config import settings

log = logging.getLogger("uvicorn.error")


BREVO_URL = "https://api.brevo.com/v3/smtp/email"


def _send_brevo(to: str, subject: str, text: str, html: str | None) -> bool:
    body = {
        "sender": {"name": "FootballDNA", "email": settings.MAIL_FROM},
        "to": [{"email": to}],
        "subject": subject,
        "textContent": text,
    }
    if html:
        body["htmlContent"] = html
    try:
        r = httpx.post(
            BREVO_URL,
            json=body,
            headers={"api-key": settings.BREVO_API_KEY, "accept": "application/json"},
            timeout=20,
        )
        if r.status_code >= 300:
            log.error("Brevo rejected %r to %s: %s %s", subject, to, r.status_code, r.text[:300])
            return False
        return True
    except httpx.HTTPError as exc:
        log.error("Brevo request for %r to %s failed: %s", subject, to, exc)
        return False


def send_email(to: str, subject: str, text: str, html: str | None = None) -> bool:
    if not settings.email_enabled:
        log.warning("Email not configured; skipped %r to %s", subject, to)
        return False
    if settings.BREVO_API_KEY:
        return _send_brevo(to, subject, text, html)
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
