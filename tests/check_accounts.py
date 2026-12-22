"""Integration tests: set RELOAD_TEST_DATABASE_URL to a dedicated *_test database.
No TRUNCATE/DROP is used. Fixtures remain in that explicitly selected database.
"""

import os
import unittest
from uuid import uuid4
from urllib.parse import urlparse
from unittest.mock import patch

TEST_DSN = os.getenv("RELOAD_TEST_DATABASE_URL", "")


@unittest.skipUnless(
    TEST_DSN, "Укажите отдельную RELOAD_TEST_DATABASE_URL с именем базы *_test"
)
class AccountsIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not urlparse(TEST_DSN).path.endswith("_test"):
            raise RuntimeError(
                "Проверка разрешена только для отдельной базы с именем *_test."
            )
        cls.environment = patch.dict(os.environ, {"RELOAD_DATABASE_URL": TEST_DSN})
        cls.environment.start()
        from reload_app.database.schema import init_db

        init_db()
        init_db()

    @classmethod
    def tearDownClass(cls):
        cls.environment.stop()

    def setUp(self):
        from reload_app.services import accounts
        from reload_app.web.context import actor

        self.accounts = accounts
        self.actor = actor
        self.password = "Reload-test-2026!"
        suffix = uuid4().hex[:16]
        self.user = accounts.register(
            "Проверка " + suffix,
            suffix + "@example.test",
            self.password,
            self.password,
            remote=suffix,
        )
        self.marker = actor.set(self.user)

    def tearDown(self):
        self.actor.reset(self.marker)

    def test_sessions_revoke(self):
        token = self.accounts.login(
            self.user["email"], self.password, remote=str(self.user["id"])
        )
        self.assertEqual(self.accounts.session_user(token)["id"], self.user["id"])
        self.accounts.logout(token)
        self.assertIsNone(self.accounts.session_user(token))

    def test_password_hash(self):
        hashed = self.accounts.password_hash(self.password)
        self.assertNotIn(self.password, hashed)
        self.assertTrue(self.accounts.password_matches(self.password, hashed))
        self.assertFalse(self.accounts.password_matches("wrong", hashed))

    def test_shared_orders_and_stale_update(self):
        from reload_app.database import projects
        from reload_app.services.projects import project_data

        data = project_data(
            dict(
                name="Заказ QA",
                client="Клиент QA",
                service="Сайт",
                status="В работе",
                budget=100,
            )
        )
        key = projects.save_project(data)
        snapshot = projects.fetch_one(key)
        projects.save_project({**data, "budget": 200}, snapshot)
        with self.assertRaises(ValueError):
            projects.save_project(data, snapshot)
        suffix = uuid4().hex[:16]
        other = self.accounts.register(
            "Другое пространство",
            suffix + "@example.test",
            self.password,
            self.password,
            remote=suffix,
        )
        marker = self.actor.set(other)
        try:
            self.assertEqual(other["workspace_id"], self.user["workspace_id"])
            self.assertIsNotNone(projects.fetch_one(key))
            with self.assertRaises(ValueError):
                projects.delete_project(snapshot)
        finally:
            self.actor.reset(marker)

    def test_recovery_single_use(self):
        from reload_app.services import mail
        import re

        with (
            patch.dict(
                os.environ,
                {
                    "RELOAD_SMTP_HOST": "test.invalid",
                    "RELOAD_SMTP_USER": "test",
                    "RELOAD_SMTP_PASSWORD": "test",
                    "RELOAD_SMTP_FROM": "test@example.test",
                },
            ),
            patch.object(mail, "send_message") as send,
        ):
            self.accounts.request_code(self.user["email"], remote=str(self.user["id"]))
            code = re.search(r"\d{8}", send.call_args.args[2]).group()
            self.accounts.confirm_code(
                self.user["email"], code, new=self.password, confirmation=self.password
            )
            with self.assertRaises(ValueError):
                self.accounts.confirm_code(
                    self.user["email"],
                    code,
                    new=self.password,
                    confirmation=self.password,
                )


if __name__ == "__main__":
    unittest.main()
