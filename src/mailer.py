"""Excel raporunu SMTP ile e-posta eki olarak gönderir.

Ortam değişkenleri (GCP'de Secret Manager'dan gelir):
  SMTP_HOST (vars. smtp.office365.com), SMTP_PORT (587), SMTP_USER, SMTP_PASSWORD,
  MAIL_FROM (vars. SMTP_USER), MAIL_TO (virgülle ayrılmış alıcılar)
"""
import os
import smtplib
from email.message import EmailMessage
from pathlib import Path


def send_report(path: str, subject: str, body: str) -> None:
    host = os.getenv("SMTP_HOST", "smtp.office365.com")
    port = int(os.getenv("SMTP_PORT", "587"))
    user, pwd = os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"]
    to = [a.strip() for a in os.environ["MAIL_TO"].split(",") if a.strip()]

    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, os.getenv("MAIL_FROM", user), ", ".join(to)
    msg.set_content(body)
    msg.add_attachment(Path(path).read_bytes(), maintype="application",
                       subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       filename=Path(path).name)
    with smtplib.SMTP(host, port, timeout=60) as s:
        s.starttls()
        s.login(user, pwd)
        s.send_message(msg)
