import asyncio
import os
import smtplib
from email.message import EmailMessage


def _send_sync(to_emails: list[str], subject: str, body: str) -> int:
    host = os.getenv("SMTP_HOST", "127.0.0.1").strip() or "127.0.0.1"
    port = int(os.getenv("SMTP_PORT", "1025"))
    sender = os.getenv("SMTP_FROM", "r13-patrimoine@univ-annaba.dz").strip()
    recipients = [addr.strip() for addr in to_emails if addr and addr.strip()]
    if not recipients:
        return 0
    sent = 0
    try:
        with smtplib.SMTP(host, port, timeout=3.0) as smtp:
            for recipient in recipients:
                msg = EmailMessage()
                msg["From"] = sender
                msg["To"] = recipient
                msg["Subject"] = subject
                msg.set_content(body)
                smtp.send_message(msg)
                sent += 1
    except Exception:
        return 0
    return sent


async def send_smtp_email(to_emails: list[str], subject: str, body: str) -> int:
    return await asyncio.to_thread(_send_sync, to_emails, subject, body)
