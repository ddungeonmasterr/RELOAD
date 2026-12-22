"""Presentation smoke tests. No database or network is touched.

Run: QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -p 'check_*.py'
On Windows omit QT_QPA_PLATFORM=offscreen to watch the test window.
"""

import os

os.environ["RELOAD_REDUCED_MOTION"] = "1"
from datetime import date, timedelta
import time
import unittest
from unittest.mock import patch
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from reload_app.desktop.main_window import DesktopWindow, PAGES
from reload_app.desktop.tokens import COLORS


def fixture():
    return [
        dict(
            id=i,
            name=f"Заказ {i}",
            client="Учебная студия",
            service="Дизайн сайта",
            status=state,
            budget=i * 100000,
            deadline=date.today() + timedelta(days=i - 2),
            task="Тест",
        )
        for i, state in enumerate(
            ["В работе", "Планируется", "На проверке", "Завершён"], 1
        )
    ]


class DesignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")

    def settle(self):
        end = time.monotonic() + 5
        while time.monotonic() < end:
            self.app.processEvents()
            if not self.window.jobs.threads and (
                self.window.expert is None or not self.window.expert.threads
            ):
                break
            QTest.qWait(10)
        self.app.processEvents()
        self.assertFalse(self.window.jobs.threads)

    def setUp(self):
        self.patches = [
            patch("reload_app.desktop.main_window.fetch_all", side_effect=fixture),
            patch("reload_app.desktop.expert_window.fetch_all", side_effect=fixture),
        ]
        for item in self.patches:
            item.start()
        self.window = DesktopWindow()
        self.window.show()
        self.settle()

    def tearDown(self):
        self.settle()
        if self.window.editor:
            self.window.editor.reject()
        self.window.close()
        self.app.processEvents()
        for item in self.patches:
            item.stop()

    def test_all_eight_pages(self):
        for i, (title, _) in enumerate(PAGES):
            QTest.mouseClick(self.window.nav[i], Qt.LeftButton)
            self.settle()
            self.assertEqual(self.window.title.text(), title)
            self.assertTrue(self.window.nav[i].isChecked())

    def test_real_filter_values(self):
        QTest.mouseClick(self.window.kpi_cards["active"], Qt.LeftButton)
        self.assertEqual(self.window.table.rowCount(), 1)
        self.assertEqual(self.window.status_filter.currentData(), "В работе")
        self.window.orders_view(due="Просрочено")
        self.assertEqual(self.window.table.rowCount(), 1)

    def test_empty_and_validation_states(self):
        self.window.orders_view()
        self.window.search.setText("нет такого заказа")
        self.assertFalse(self.window.orders_empty.isHidden())
        self.window.new_order()
        self.app.processEvents()
        self.window.editor.submit()
        self.assertIn("Название", self.window.editor.name.inline_error.text())
        self.assertFalse(self.window.editor.saving)

    def test_compact_keyboard_navigation(self):
        self.window.resize(900, 820)
        self.app.processEvents()
        self.assertEqual(self.window.sidebar.width(), 76)
        positions = [
            self.window.kpi_grid.getItemPosition(self.window.kpi_grid.indexOf(f))[:2]
            for key, f in self.window.kpi_cards.items()
            if key != "budget"
        ]
        self.assertEqual(positions, [(0, 0), (0, 1), (0, 2)])
        self.assertEqual(self.window.overview_grid.indexOf(self.window.summary), 0)
        self.assertEqual(self.window.overview_grid.getItemPosition(2)[:2], (2, 0))
        QTest.keyClick(self.window, Qt.Key_K, Qt.ControlModifier)
        self.app.processEvents()
        self.assertTrue(self.window.search.hasFocus())

    def test_tabular_numbers(self):
        from PySide6.QtGui import QFontMetrics

        metrics = QFontMetrics(self.window.metrics["budget"].font())
        self.assertEqual(
            metrics.horizontalAdvance("111111"), metrics.horizontalAdvance("888888")
        )

    def test_muted_text_contrast(self):
        def luminance(h):
            values = [int(h[i : i + 2], 16) / 255 for i in (1, 3, 5)]
            linear = [
                v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
                for v in values
            ]
            return sum(v * w for v, w in zip(linear, [0.2126, 0.7152, 0.0722]))

        for foreground in ("text_primary", "text_secondary", "text_muted"):
            for background in ("bg_base", "surface_1", "surface_2"):
                low, high = sorted(
                    [luminance(COLORS[foreground]), luminance(COLORS[background])]
                )
                self.assertGreaterEqual((high + 0.05) / (low + 0.05), 4.5)


if __name__ == "__main__":
    unittest.main()
