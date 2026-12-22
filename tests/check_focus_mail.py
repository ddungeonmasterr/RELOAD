"""Desktop regression checks. No external mail delivery or database required."""

import os
import unittest
from datetime import date, timedelta
from email import policy
from email.parser import BytesParser
from unittest.mock import patch
from PySide6.QtCore import Qt, QSettings
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from reload_app.desktop.main_window import DesktopWindow
from reload_app.desktop.tokens import COLORS, THEMES
from reload_app.services import mail, settings


class FocusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")

    def test_board_scroll_does_not_change_status(self):
        from PySide6.QtCore import QPoint, QPointF
        from PySide6.QtGui import QWheelEvent
        from reload_app.desktop.components import StatusBox

        box = StatusBox()
        box.addItems(["Планируется", "В работе", "Завершён"])
        box.setCurrentIndex(1)
        box.show()
        box.setFocus()
        self.app.processEvents()
        for delta in (120, -120):
            event = QWheelEvent(
                QPointF(5, 5),
                QPointF(5, 5),
                QPoint(),
                QPoint(0, delta),
                Qt.NoButton,
                Qt.NoModifier,
                Qt.NoScrollPhase,
                False,
            )
            QApplication.sendEvent(box, event)
            self.assertEqual(box.currentIndex(), 1)
            self.assertFalse(event.isAccepted())
        box.close()

    def test_focused_cell_content_and_selection(self):
        rows = [
            dict(
                id=i,
                name=f"Проект {i}",
                client="Архитектурное бюро",
                service="Дизайн сайта",
                status=status,
                budget=720000,
                deadline=date.today() - timedelta(days=13),
                task="",
            )
            for i, status in enumerate(
                ["Планируется", "В работе", "На проверке", "Завершён"], 1
            )
        ]
        from tempfile import TemporaryDirectory

        with (
            TemporaryDirectory() as tmp,
            patch("reload_app.desktop.main_window.fetch_all", return_value=rows),
            patch(
                "reload_app.desktop.main_window.theme_settings",
                return_value=QSettings(tmp + "/settings.ini", QSettings.IniFormat),
            ),
        ):
            window = DesktopWindow()
            window.resize(1420, 850)
            window.show()
            window.navigate(1)
            QTest.qWait(220)
            window.sync_timer.stop()
            table = window.table
            view = table.viewport()
            self.assertEqual(table.rowCount(), 4)
            palettes = set()
            for theme in THEMES:
                window.change_theme(theme)
                self.app.processEvents()
                palettes.add(
                    tuple(
                        COLORS[tone + "_soft"]
                        for tone in ["planned", "info", "warning", "success"]
                    )
                )
                for row in range(4):
                    for col in (2, 4, 5, 6):
                        rect = table.visualItemRect(table.item(row, col))
                        pos = table.visualItemRect(table.item(row, 1)).center()
                        QTest.mouseClick(view, Qt.LeftButton, pos=pos)
                        inner = rect.adjusted(6, 5, -6, -5)
                        before = view.grab(inner).toImage()
                        QTest.mouseClick(view, Qt.LeftButton, pos=rect.center())
                        self.assertTrue(table.hasFocus())
                        self.assertEqual(table.currentColumn(), col)
                        after = view.grab(inner).toImage()
                        self.assertFalse(after.isNull())
                        self.assertEqual(before, after, (theme, row, col))
                if os.getenv("RELOAD_QA_CAPTURE"):
                    QTest.mouseClick(
                        view,
                        Qt.LeftButton,
                        pos=table.visualItemRect(table.item(0, 4)).center(),
                    )
                    table.grab().save(
                        os.path.join(os.environ["RELOAD_QA_CAPTURE"], theme + ".png")
                    )
            self.assertEqual(len(palettes), 3)
            table.setCurrentCell(0, 2)
            key = window.selected_id()
            window.search.setText(f"Проект {key}")
            self.assertEqual(window.selected_id(), key)
            window.search.setText(f"Проект {1 if key != 1 else 2}")
            self.assertIsNone(window.selected_id())
            self.assertFalse(window.delete_button.isEnabled())
            window.close()


class MailTests(unittest.TestCase):
    def test_draft_has_one_attachment_and_no_smtp(self):
        with patch.object(mail, "connection") as smtp:
            draft = mail.compose_message(
                "reader@example.test",
                "Отчёт",
                "Во вложении.",
                (b"pdf", "report.pdf", "application/pdf"),
            )
            copy = BytesParser(policy=policy.default).parsebytes(
                draft.as_bytes(policy=policy.SMTP)
            )
            self.assertEqual(copy["X-Unsent"], "1")
            self.assertEqual(copy["Subject"], "Отчёт")
            self.assertEqual(copy["To"], "reader@example.test")
            self.assertEqual(
                [a.get_payload(decode=True) for a in copy.iter_attachments()], [b"pdf"]
            )
            smtp.assert_not_called()

    def test_gmail_and_no_reusing_password_on_another_server(self):
        data = dict(
            host="smtp.gmail.com",
            user="user@example.test",
            password="abcd efgh ijkl mnop",
        )
        profile = settings.mail_profile(data, {})
        self.assertEqual(profile["password"], "abcdefghijklmnop")
        with self.assertRaises(ValueError):
            settings.mail_profile(
                dict(data, host="other.example.test", password=""), profile
            )
        with self.assertRaises(ValueError):
            settings.mail_profile(dict(data, password="short"), {})
        with (
            patch("reload_app.services.accounts.require_owner"),
            patch.object(settings, "connection_credentials", return_value={}),
            patch.object(mail, "test_connection", side_effect=ValueError("rejected")),
            patch.object(settings, "_save") as save,
        ):
            with self.assertRaisesRegex(ValueError, "rejected"):
                settings.verify_and_save_mail(data)
            save.assert_not_called()
