"""Send the daily digest by email (SMTP over SSL). Free with a Gmail app password."""

import os
import smtplib
from email.message import EmailMessage


def send_email(subject: str, html_body: str, text_body: str) -> None:
    user = os.getenv("SMTP_USER")
    password = os.getenv("SMTP_PASSWORD")
    if not user or not password:
        # Fail loudly: a "successful" run without an email would stop the day's retries.
        raise ValueError("Missing SMTP_USER / SMTP_PASSWORD. Use --no-email to run without sending.")

    host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    port = int(os.getenv("SMTP_PORT", "465"))
    to = os.getenv("EMAIL_TO") or user

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = user
    msg["To"] = to
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    with smtplib.SMTP_SSL(host, port, timeout=30) as smtp:
        smtp.login(user, password)
        smtp.send_message(msg)
    print("[email] digest sent.")  # never log the address or the content: CI logs are public
