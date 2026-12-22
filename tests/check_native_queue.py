"""Threading and small-screen regressions; no database or network required."""

import time
import unittest
from unittest.mock import patch
from PySide6.QtCore import QThread, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMainWindow
from reload_app.desktop.common import Jobs, STYLE
from reload_app.desktop.project_dialog import ProjectDialog
from reload_app.desktop.auth_window import AuthWindow
from reload_app.web.context import actor


class NativeQueueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")

    def settle(self, jobs):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            self.app.processEvents()
            QTest.qWait(5)
            if not jobs.threads:
                return
        self.fail("Очередь фоновых задач не завершилась")

    def test_callbacks_return_to_gui_and_can_chain(self):
        owner = QMainWindow()
        jobs = Jobs(owner)
        result = []

        def first(value):
            result.append((value, QThread.currentThread() is self.app.thread()))
            jobs.run(
                lambda: 2,
                lambda v: result.append(
                    (v, QThread.currentThread() is self.app.thread())
                ),
            )

        jobs.run(lambda: 1, first)
        self.settle(jobs)
        self.assertEqual(result, [(1, True), (2, True)])
        owner.close()

    def test_slow_worker_keeps_gui_responsive(self):
        owner = QMainWindow()
        jobs = Jobs(owner)
        ticks = []
        timer = QTimer()
        timer.timeout.connect(lambda: ticks.append(1))
        timer.start(10)
        jobs.run(lambda: time.sleep(0.18), lambda _: None)
        self.settle(jobs)
        timer.stop()
        self.assertGreaterEqual(len(ticks), 5)
        owner.close()

    def test_account_context_is_propagated(self):
        owner = QMainWindow()
        jobs = Jobs(owner)
        result = []
        mark = actor.set({"workspace_id": 987})
        try:
            jobs.run(lambda: actor.get()["workspace_id"], result.append)
        finally:
            actor.reset(mark)
        self.settle(jobs)
        self.assertEqual(result, [987])
        owner.close()

    def test_revoked_session_does_not_execute_operation(self):
        owner = QMainWindow()
        jobs = Jobs(owner, session_token="test-only")
        operations = []
        errors = []
        with patch("reload_app.services.accounts.session_user", return_value=None):
            jobs.run(lambda: operations.append(1), lambda _: None, errors.append)
            self.settle(jobs)
        self.assertFalse(operations)
        self.assertTrue(errors)
        owner.close()

    def test_order_dialog_footer_fits_screen(self):
        owner = QMainWindow()
        owner.setStyleSheet(STYLE)
        owner.show()
        dialog = ProjectDialog(owner)
        dialog.show()
        self.app.processEvents()
        self.assertLessEqual(
            dialog.frameGeometry().height(),
            dialog.screen().availableGeometry().height(),
        )
        self.assertLess(
            dialog.save_button.mapTo(
                dialog, dialog.save_button.rect().bottomRight()
            ).y(),
            dialog.height(),
        )
        self.assertTrue(dialog.save_button.isVisible())
        dialog.reject()
        owner.close()

    def test_native_registration_is_available(self):
        auth = AuthWindow()
        auth.show()
        auth.switch("register")
        self.app.processEvents()
        self.assertEqual(
            set(auth.fields), {"name", "email", "password", "confirmation"}
        )
        self.assertEqual(auth.submit_button.text(), "Создать аккаунт")
        auth.close()


if __name__ == "__main__":
    unittest.main()
