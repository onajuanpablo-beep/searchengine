from __future__ import annotations

import smtplib
import ssl
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from .config import EmailConfig

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 587


def send_email(
    cfg: EmailConfig, subject: str, html_body: str, text_body: str
) -> None:
    if not cfg.is_configured:
        raise RuntimeError(
            "Email not configured: set GMAIL_USER, GMAIL_APP_PASSWORD and EMAIL_TO "
            "in .env (see .env.example)."
        )

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = cfg.user
    msg["To"] = ", ".join(cfg.to)
    if cfg.cc:
        msg["Cc"] = ", ".join(cfg.cc)
    msg.attach(MIMEText(text_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    context = ssl.create_default_context()
    with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=30) as server:
        server.starttls(context=context)
        server.login(cfg.user, cfg.app_password)
        server.sendmail(cfg.user, cfg.to + cfg.cc, msg.as_string())
