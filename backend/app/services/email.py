"""Minimal SMTP delivery adapter; never logs message bodies or reset tokens."""
import smtplib
from email.message import EmailMessage

from app.core.config import get_settings


def send_password_reset_email(recipient: str, reset_url: str) -> bool:
    settings = get_settings()
    if not all((settings.smtp_host, settings.smtp_from, settings.frontend_base_url)):
        return False

    message = EmailMessage()
    message["Subject"] = "بازیابی رمز عبور دبیر"
    message["From"] = settings.smtp_from
    message["To"] = recipient
    message.set_content(
        "برای تعیین رمز عبور جدید، پیوند زیر را باز کنید. "
        "این پیوند فقط یک‌بار و به مدت ۳۰ دقیقه معتبر است.\n\n"
        f"{reset_url}\n\n"
        "اگر این درخواست از طرف شما نبوده است، این پیام را نادیده بگیرید."
    )
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.ehlo()
            if settings.smtp_username and settings.smtp_password:
                smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(message)
        return True
    except (OSError, smtplib.SMTPException):
        # Do not expose provider details or the reset URL to the API caller.
        return False
