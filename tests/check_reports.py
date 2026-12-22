"""Readable exports must explain data without leaking technical analysis blobs."""

from datetime import date
import unittest
from io import BytesIO
from reload_app.services.report_content import build_report
from reload_app.services.reports import report_lines, word_document, pdf_document


class ReportPresentationTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            dict(
                id=1,
                name="Сайт",
                client="Клиент",
                status="В работе",
                deadline=date(2026, 12, 8),
                budget=720000,
            )
        ]
        self.analysis = {
            "input_data": {
                "basis": "Учебный пример",
                "alternatives": [
                    dict(
                        project_id=1,
                        name="Сайт",
                        status="В работе",
                        deadline="2026-12-08",
                        budget=720000,
                    )
                ],
            },
            "result": {
                "date": "2026-12-05",
                "provider": "local_ml",
                "recommended_project_id": 1,
                "input_facts": {
                    "projects": [
                        {
                            "project_id": 1,
                            "rank": 1,
                            "weighted_score": 8.0833,
                            "days_left": 3,
                            "averages": {"readiness": 7},
                        }
                    ]
                },
                "items": [
                    {
                        "project_id": 1,
                        "risk": 0.46655,
                        "level": "Средний",
                        "factors": [
                            {"name": "Близость срока", "logit_contribution": 1.44}
                        ],
                        "action": "Назначить проверку.",
                    }
                ],
            },
        }

    def test_ai_is_plain_language_and_rounded(self):
        text = "\n".join(report_lines(self.rows, "Все заказы", self.analysis))
        for word in [
            "46,7%",
            "8,08 из 10",
            "до срока осталось мало времени",
            "Назначить проверку",
            "не являются проверенной вероятностью",
        ]:
            self.assertIn(word, text)
        for word in [
            "logit_contribution",
            "request_id",
            "coefficients",
            '"input_data"',
            "32768",
        ]:
            self.assertNotIn(word, text)

    def test_dates_currency_and_empty_state(self):
        parts = build_report(self.rows, today=date(2026, 12, 5))
        self.assertIn("08.12.2026", parts[2]["rows"][0][3])
        self.assertEqual(parts[2]["rows"][0][-1], "720 000")
        self.assertIn(
            "По выбранным условиям заказов нет.", build_report([])[2]["paragraphs"]
        )

    def test_changed_snapshot_is_explained(self):
        changed = [{**self.rows[0], "budget": 730000}]
        text = "\n".join(report_lines(changed, "", self.analysis))
        self.assertIn("После анализа изменились сведения", text)

    def test_word_has_native_tables_and_headings(self):
        from docx import Document

        doc = Document(
            BytesIO(word_document(build_report(self.rows, analysis=self.analysis)))
        )
        self.assertEqual(doc.tables[0].cell(0, 1).text, "Заказ и клиент")
        self.assertTrue(any(p.style.name == "Heading 1" for p in doc.paragraphs))
        self.assertTrue(any("46,7%" in p.text for p in doc.paragraphs))

    def test_pdf_has_valid_header(self):
        self.assertTrue(
            pdf_document(build_report(self.rows, analysis=self.analysis)).startswith(
                b"%PDF-"
            )
        )
