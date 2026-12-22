"""SMTP acceptance is not delivery; ambiguous sends never auto-retry."""

import os
import smtplib
import ssl
from email.message import EmailMessage


class MailDeliveryError(ValueError):
    def __init__(self, message, uncertain=False):
        super().__init__(message)
        self.delivery_uncertain = uncertain


def mail_settings(profile=None):
    from .settings import connection_credentials
    from .accounts import email_address

    saved = connection_credentials().get("mail", {}) if profile is None else profile
    defaults = {
        "RELOAD_SMTP_HOST": saved.get("host", ""),
        "RELOAD_SMTP_USER": saved.get("user", ""),
        "RELOAD_SMTP_PASSWORD": saved.get("password", ""),
        "RELOAD_SMTP_FROM": saved.get("from", ""),
        "RELOAD_SMTP_PORT": str(saved.get("port", 587)),
        "RELOAD_SMTP_SSL": "1" if saved.get("ssl") else "0",
    }
    settings = {key: os.getenv(key) or value for key, value in defaults.items()}
    if profile is not None and settings != defaults:
        raise ValueError(
            "Параметры SMTP заданы при запуске RELOAD и отличаются от формы. Проверьте переменные RELOAD_SMTP_*."
        )
    if (settings["RELOAD_SMTP_HOST"], settings["RELOAD_SMTP_USER"]) != (
        defaults["RELOAD_SMTP_HOST"],
        defaults["RELOAD_SMTP_USER"],
    ) and not os.getenv("RELOAD_SMTP_PASSWORD"):
        settings["RELOAD_SMTP_PASSWORD"] = ""
    labels = {
        "RELOAD_SMTP_HOST": "сервер SMTP",
        "RELOAD_SMTP_USER": "логин отправителя",
        "RELOAD_SMTP_PASSWORD": "пароль отправителя",
        "RELOAD_SMTP_FROM": "адрес отправителя",
    }
    missing = [title for key, title in labels.items() if not settings[key]]
    if missing:
        raise ValueError(
            "Почта не настроена. Не заполнены: "
            + ", ".join(missing)
            + ". Владелец должен открыть «Настройки → Почта и ИИ» и сохранить параметры отправителя. Адрес получателя не заменяет эти настройки."
        )
    try:
        port = int(settings["RELOAD_SMTP_PORT"])
        if not 1 <= port <= 65535:
            raise ValueError()
    except (ValueError, TypeError):
        raise ValueError("Проверьте порт SMTP в настройках отправителя.") from None
    email_address(settings["RELOAD_SMTP_FROM"])
    return settings


def connection(settings):
    if settings["RELOAD_SMTP_SSL"] == "1":
        smtp = smtplib.SMTP_SSL(
            settings["RELOAD_SMTP_HOST"],
            int(settings["RELOAD_SMTP_PORT"]),
            timeout=20,
            context=ssl.create_default_context(),
        )
    else:
        smtp = smtplib.SMTP(
            settings["RELOAD_SMTP_HOST"], int(settings["RELOAD_SMTP_PORT"]), timeout=20
        )
        try:
            smtp.starttls(context=ssl.create_default_context())
        except Exception:
            smtp.close()
            raise
    return smtp


def readable_error(error, sending=False):
    if isinstance(error, ssl.SSLCertVerificationError):
        return MailDeliveryError(
            "Не удалось проверить сертификат сервера. Проверьте адрес сервера и дату на компьютере. Письмо не отправлено."
        )
    if isinstance(error, smtplib.SMTPNotSupportedError):
        return MailDeliveryError(
            "Сервер не поддерживает выбранный способ входа или защиты. Проверьте порт и режим TLS."
        )
    if isinstance(error, smtplib.SMTPAuthenticationError):
        return MailDeliveryError(
            "Сервер не принял логин или пароль отправителя. Проверьте «Настройки → Почта и ИИ». Если почтовый сервис требует пароль приложения, укажите именно его."
        )
    if isinstance(error, smtplib.SMTPRecipientsRefused):
        return MailDeliveryError(
            "Почтовый сервер отклонил адрес получателя. Проверьте адрес и попробуйте снова."
        )
    if isinstance(error, smtplib.SMTPSenderRefused):
        return MailDeliveryError(
            "Почтовый сервер отклонил адрес отправителя. Проверьте, что он разрешён для указанного логина SMTP."
        )
    if isinstance(error, smtplib.SMTPDataError):
        return MailDeliveryError(
            "Сервер отклонил письмо или вложение. Проверьте ограничения почтового сервиса и размер отчёта."
        )
    if sending:
        return MailDeliveryError(
            "Соединение прервалось во время передачи письма. Результат неизвестен: сначала проверьте почту получателя. Автоматический повтор отключён, чтобы не отправить дубликат.",
            True,
        )
    return MailDeliveryError(
        "Не удалось подключиться к почтовому серверу. Проверьте интернет, сервер SMTP, порт и режим защиты в «Настройки → Почта и ИИ». Письмо не отправлено."
    )


def test_connection(profile=None):
    from .accounts import require_owner

    require_owner()
    settings = mail_settings(profile)
    try:
        with connection(settings) as smtp:
            smtp.login(settings["RELOAD_SMTP_USER"], settings["RELOAD_SMTP_PASSWORD"])
    except (smtplib.SMTPException, OSError) as error:
        raise readable_error(error) from error
    return "Соединение установлено, логин и пароль приняты. Тестовое письмо не отправлялось."


def compose_message(recipient, subject, body, attachment=None, sender=None):
    from .accounts import email_address

    recipient = email_address(recipient)
    if "\n" in subject or "\r" in subject or not 1 <= len(subject) <= 160:
        raise ValueError("Тема должна содержать от 1 до 160 символов в одной строке.")
    message = EmailMessage()
    if sender:
        message["From"] = sender
    else:
        message["X-Unsent"] = "1"
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)
    if attachment:
        content, filename, mime = attachment
        main, sub = mime.split("/", 1)
        message.add_attachment(content, maintype=main, subtype=sub, filename=filename)
    return message


def send_message(recipient, subject, body, attachment=None):
    settings = mail_settings()
    message = compose_message(
        recipient, subject, body, attachment, settings["RELOAD_SMTP_FROM"]
    )
    sending = False
    try:
        with connection(settings) as smtp:
            smtp.login(settings["RELOAD_SMTP_USER"], settings["RELOAD_SMTP_PASSWORD"])
            sending = True
            refused = smtp.send_message(message)
            if refused:
                raise MailDeliveryError("Почтовый сервер отклонил получателя.")
    except (smtplib.SMTPException, OSError) as error:
        raise readable_error(error, sending) from error
