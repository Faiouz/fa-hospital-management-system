"""Automatic checks for the security rules. They need NO database.

Run them from the project folder:   python -m unittest discover tests -v
(In PyCharm: right-click the tests folder > Run 'Python tests in tests'.)
"""
import os
import sys
import unittest
from datetime import timedelta
from pathlib import Path

os.environ.setdefault("FA_DB_PASSWORD", "only-for-tests")          # nothing connects to the database in these tests
os.environ.setdefault("FA_SECRET_KEY", "x" * 40)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import main                                                          # noqa: E402
from password_routes import password_error                           # noqa: E402

SAME_SITE = {"Origin": "http://localhost", "Sec-Fetch-Site": "same-origin"}


def code(response):
    return response.status_code, (response.get_json(silent=True) or {}).get("code")


class CsrfGuard(unittest.TestCase):
    def setUp(self):
        self.c = main.app.test_client()

    def login(self):
        with self.c.session_transaction() as s:
            s["user_id"] = 1

    def test_request_from_another_site_is_refused(self):
        self.assertEqual(code(self.c.post("/api/login", json={}, headers={"Origin": "http://evil.example"})), (403, "origin"))
        self.assertEqual(code(self.c.post("/api/login", json={}, headers={"Sec-Fetch-Site": "cross-site"})), (403, "origin"))

    def test_logged_in_change_without_token_is_refused(self):
        self.login()
        self.assertEqual(code(self.c.post("/api/nothing", json={}, headers=SAME_SITE)), (403, "csrf"))

    def test_wrong_token_is_refused(self):
        self.login()
        self.assertEqual(code(self.c.post("/api/nothing", json={}, headers={**SAME_SITE, "X-CSRF-Token": "wrong"})), (403, "csrf"))

    def test_right_token_passes_the_guard(self):
        self.login()
        token = self.c.get("/api/csrf").get_json()["token"]
        self.assertGreater(len(token), 20)
        self.assertEqual(self.c.post("/api/nothing", json={}, headers={**SAME_SITE, "X-CSRF-Token": token}).status_code, 404)

    def test_right_token_from_another_site_is_still_refused(self):
        self.login()
        token = self.c.get("/api/csrf").get_json()["token"]
        self.assertEqual(code(self.c.post("/api/nothing", json={}, headers={"Origin": "http://evil.example", "X-CSRF-Token": token})), (403, "origin"))

    def test_anonymous_gets_no_token(self):
        self.assertEqual(self.c.get("/api/csrf").get_json()["token"], "")


class HeadersAndSessions(unittest.TestCase):
    def test_security_headers_are_sent(self):
        r = main.app.test_client().get("/login.html")
        for name in ("Content-Security-Policy", "X-Frame-Options", "X-Content-Type-Options", "Referrer-Policy", "Permissions-Policy"):
            self.assertIn(name, r.headers)
        self.assertIn("frame-ancestors", r.headers["Content-Security-Policy"])

    def test_login_expires_after_8_hours(self):
        self.assertEqual(main.app.permanent_session_lifetime, timedelta(hours=8))

    def test_favicon_exists(self):
        self.assertEqual(main.app.test_client().get("/favicon.ico").status_code, 200)

    def test_demo_accounts_are_hidden_by_default(self):
        self.assertFalse(main.app.test_client().get("/api/demo-info").get_json()["demo"])


class PasswordRules(unittest.TestCase):
    def test_good_passwords(self):
        for p in ("Abcdefg1", "correct-horse-battery-9"):
            self.assertEqual(password_error(p), "")

    def test_bad_passwords(self):
        for p in ("short1", "alllettersnodigit", "12345678", "", None, "a1" + "b" * 80):
            self.assertNotEqual(password_error(p), "", p)


if __name__ == "__main__":
    unittest.main()
