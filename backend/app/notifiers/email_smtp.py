import asyncio
from email.message import EmailMessage
import smtplib


def _send_gmail_sync(gmail_user: str, app_password: str, recipients: list[str], subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["From"] = gmail_user
    msg["To"] = ", ".join(recipients)
    msg["Subject"] = subject
    msg.set_content(body)

    with smtplib.SMTP("smtp.gmail.com", 587, timeout=15) as server:
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(gmail_user, app_password)
        server.send_message(msg)


async def send_gmail_message(
    gmail_user: str,
    app_password: str,
    email_to: str,
    subject: str,
    body: str,
) -> tuple[bool, str]:
    """Send an email notification through Gmail SMTP (STARTTLS 587)."""
    recipients = [addr.strip() for addr in (email_to or "").split(",") if addr.strip()]
    if not gmail_user or not app_password or not recipients:
        return False, "Faltan credenciales de Gmail o destinatarios"

    try:
        await asyncio.to_thread(_send_gmail_sync, gmail_user, app_password, recipients, subject, body)
        return True, f"Email enviado a {', '.join(recipients)}"
    except Exception as exc:
        return False, f"Error SMTP Gmail: {exc}"
