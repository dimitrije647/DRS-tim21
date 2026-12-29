"""Plain-text worker mail transport. Keep server replies and addresses out of task errors."""

import smtplib
import ssl
from email.message import EmailMessage

from flask import current_app


class TemporaryMailError(Exception):
    pass


class PermanentMailError(Exception):
    pass


def send_text(recipient: str, subject: str, body: str) -> None:
    config = current_app.config
    message = EmailMessage()
    message["From"] = config["MAIL_DEFAULT_SENDER"]
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)
    if config["MAIL_BACKEND"] == "console":
        current_app.logger.info("Console mail prepared (delivery disabled)")
        return
    if config["MAIL_BACKEND"] != "smtp" or not config["MAIL_SERVER"]:
        raise PermanentMailError("Invalid mail configuration")
    username, password = config["MAIL_USERNAME"], config["MAIL_PASSWORD"]
    if bool(username) != bool(password):
        raise PermanentMailError("Incomplete SMTP credentials")

    smtp = None
    try:
        smtp = smtplib.SMTP(config["MAIL_SERVER"], config["MAIL_PORT"], timeout=5)
        smtp.starttls(context=ssl.create_default_context())
        if username:
            smtp.login(username, password)
        refused = smtp.send_message(message, to_addrs=[recipient])
        if refused:
            raise smtplib.SMTPRecipientsRefused(refused)
    except smtplib.SMTPRecipientsRefused as exc:
        code, _ = next(iter(exc.recipients.values()))
    except smtplib.SMTPResponseException as exc:
        code = exc.smtp_code
    except smtplib.SMTPServerDisconnected:
        raise TemporaryMailError("SMTP disconnected") from None
    except (smtplib.SMTPException, ssl.SSLCertVerificationError):
        raise PermanentMailError("SMTP protocol or certificate error") from None
    except OSError:
        raise TemporaryMailError("Mail server unavailable") from None
    else:
        # Accepted for our sole recipient. QUIT cannot change that outcome.
        try:
            status, _ = smtp.docmd("QUIT")
            if status != 221:
                current_app.logger.warning("SMTP QUIT rejected after acceptance")
        except OSError:
            current_app.logger.warning("SMTP QUIT failed after acceptance")
        return
    finally:
        if smtp is not None:
            try:
                smtp.close()
            except OSError:
                current_app.logger.warning("SMTP connection cleanup failed")

    error = TemporaryMailError if 400 <= code < 500 else PermanentMailError
    raise error(f"SMTP status {code}")
