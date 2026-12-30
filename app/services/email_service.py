import logging
import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import settings
from app.core.log_utils import describe_error

logger = logging.getLogger(__name__)


def is_email_configured() -> bool:
    return bool(settings.SMTP_HOST.strip() and settings.SMTP_FROM.strip())


def send_password_reset_email(recipient: str, code: str, valid_minutes: int) -> None:
    """Send a reset code. Runs after the response, so a failure is only logged."""
    try:
        message = EmailMessage()
        message["Subject"] = "Your DiaCare password reset code"
        message["From"] = settings.SMTP_FROM
        message["To"] = recipient
        message.set_content(
            f"Your DiaCare password reset code is {code}\n\n"
            f"It works for {valid_minutes} minutes. If you did not ask for it, you can "
            "ignore this email: your password has not changed.\n"
        )
        context = ssl.create_default_context()
        if settings.SMTP_USE_SSL:
            server = smtplib.SMTP_SSL(
                settings.SMTP_HOST, settings.SMTP_PORT, timeout=15, context=context
            )
        else:
            server = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15)
        with server:
            if not settings.SMTP_USE_SSL:
                server.starttls(context=context)
            if settings.SMTP_USERNAME:
                server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            server.send_message(message)
    except Exception as exc:
        logger.error("Password reset email could not be sent (%s)", describe_error(exc))
