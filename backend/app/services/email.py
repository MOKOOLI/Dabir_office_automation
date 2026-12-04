"""Minimal SMTP delivery adapter; never logs message bodies or bearer tokens."""
import smtplib
from email.message import EmailMessage

from app.core.config import get_settings


def _send(message: EmailMessage) -> bool:
    settings = get_settings()
    if not all((settings.smtp_host, settings.smtp_from)):
        return False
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
        return False


def send_password_reset_email(recipient: str, reset_url: str) -> bool:
    message = EmailMessage()
    message["Subject"] = "بازیابی رمز عبور دبیر"
    message["From"] = get_settings().smtp_from
    message["To"] = recipient
    message.set_content(
        "برای تعیین رمز عبور جدید، پیوند زیر را باز کنید. "
        "این پیوند فقط یک‌بار و به مدت ۳۰ دقیقه معتبر است.\n\n"
        f"{reset_url}\n\n"
        "اگر این درخواست از طرف شما نبوده است، این پیام را نادیده بگیرید."
    )
    return _send(message)


def send_invitation_email(recipient: str, invitation_url: str, organization_name: str) -> bool:
    message = EmailMessage()
    message["Subject"] = "دعوت به همکاری در سامانه دبیر"
    message["From"] = get_settings().smtp_from
    message["To"] = recipient
    message.set_content(
        f"شما برای همکاری در سازمان «{organization_name}» در سامانه دبیر دعوت شده‌اید.\n\n"
        "برای پذیرش دعوت، پیوند زیر را باز کنید. این پیوند به مدت ۷ روز معتبر و یک‌بارمصرف است.\n\n"
        f"{invitation_url}\n\n"
        "اگر این دعوت برای شما نیست، این پیام را نادیده بگیرید."
    )
    return _send(message)
