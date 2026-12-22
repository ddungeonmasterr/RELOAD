"""SMTP errors are classified without making external connections."""

import os
import smtplib
import unittest
from unittest.mock import patch, MagicMock
from reload_app.services import mail


class MailFeedbackTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(
            os.environ,
            {
                "RELOAD_SMTP_HOST": "smtp.example.test",
                "RELOAD_SMTP_PORT": "587",
                "RELOAD_SMTP_USER": "sender@example.test",
                "RELOAD_SMTP_PASSWORD": "fake-secret",
                "RELOAD_SMTP_FROM": "sender@example.test",
                "RELOAD_SMTP_SSL": "0",
            },
        )
        self.env.start()
        self.saved = patch(
            "reload_app.services.settings.connection_credentials", return_value={}
        )
        self.saved.start()

    def tearDown(self):
        self.env.stop()
        self.saved.stop()

    def test_missing_configuration_names_the_correct_tab(self):
        with patch.dict(
            os.environ,
            {
                "RELOAD_SMTP_HOST": "",
                "RELOAD_SMTP_USER": "",
                "RELOAD_SMTP_PASSWORD": "",
                "RELOAD_SMTP_FROM": "",
            },
        ):
            with self.assertRaisesRegex(ValueError, "Почта и ИИ"):
                mail.mail_settings()

    def test_invalid_port_is_actionable(self):
        with patch.dict(os.environ, {"RELOAD_SMTP_PORT": "bad"}):
            with self.assertRaisesRegex(ValueError, "порт SMTP"):
                mail.mail_settings()

    def test_authentication_failure_is_safe_to_retry(self):
        smtp = MagicMock()
        smtp.login.side_effect = smtplib.SMTPAuthenticationError(535, b"rejected")
        with patch.object(mail, "connection") as connect:
            connect.return_value.__enter__.return_value = smtp
            with self.assertRaises(mail.MailDeliveryError) as result:
                mail.send_message("recipient@example.test", "Отчёт", "Текст")
        self.assertFalse(result.exception.delivery_uncertain)
        self.assertIn("логин или пароль", str(result.exception))
        smtp.send_message.assert_not_called()

    def test_connection_loss_during_send_remains_uncertain(self):
        smtp = MagicMock()
        smtp.send_message.side_effect = smtplib.SMTPServerDisconnected("lost")
        with patch.object(mail, "connection") as connect:
            connect.return_value.__enter__.return_value = smtp
            with self.assertRaises(mail.MailDeliveryError) as result:
                mail.send_message("recipient@example.test", "Отчёт", "Текст")
        self.assertTrue(result.exception.delivery_uncertain)

    def test_generated_file_is_attached(self):
        smtp = MagicMock()
        smtp.send_message.return_value = {}
        with patch.object(mail, "connection") as connect:
            connect.return_value.__enter__.return_value = smtp
            mail.send_message(
                "recipient@example.test",
                "Отчёт",
                "Текст",
                (b"file", "report.pdf", "application/pdf"),
            )
        message = smtp.send_message.call_args.args[0]
        self.assertEqual(
            list(message.iter_attachments())[0].get_filename(), "report.pdf"
        )
