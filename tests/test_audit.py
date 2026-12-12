"""Checks for the Admin audit log page. No database is needed: the database calls are replaced by small fake answers."""
import datetime as dt
import os
import re
import sys
import unittest
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from unittest import mock

os.environ.setdefault("FA_DB_PASSWORD", "only-for-tests")
os.environ.setdefault("FA_SECRET_KEY", "x" * 40)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import main                                                  # noqa: E402
import audit_routes                                          # noqa: E402

BASE = Path(__file__).resolve().parent.parent


def user(role):
    return {"user_id": 1, "first_name": "Test", "last_name": "User", "role": role}


def entry(log_id, action, who="Amina Lin", role="Doctor", details="", record="PT-2026-0001", table="patient"):
    return {"log_id": log_id, "action": action, "table_name": table, "record_id": record, "details": details,
            "created_at": dt.datetime(2026, 11, 27, 9, 30, 5), "user_id": 7 if who else None, "who": who, "role": role}


class Fake:
    """Answers each query of the audit page and remembers the SQL and the parameters."""
    def __init__(self, rows=None, total=None):
        self.rows = rows if rows is not None else [entry(3, "HISTORY_VIEW"), entry(2, "LOGIN_FAIL", who=None, role=None, details="amina@fa.test")]
        self.total = len(self.rows) if total is None else total
        self.calls = []

    def query(self, sql, params=None):
        self.calls.append((sql, params))
        if sql.startswith("SELECT COUNT(*) AS total"):
            return [{"total": Decimal("120"), "day": Decimal("9"), "failed": Decimal("2"), "opened": Decimal("4"), "notice": Decimal("6")}]
        if sql.startswith("SELECT COUNT(*) AS n"):
            return [{"n": self.total}]
        if "FROM user_account u JOIN role r" in sql:
            return [{"user_id": 7, "name": "Amina Lin", "role": "Doctor"}]
        if "FROM audit_log a LEFT JOIN" in sql:
            return self.rows
        return []

    def entries_call(self):
        return [c for c in self.calls if c[0].startswith("SELECT a.log_id")][0]


class Rights(unittest.TestCase):
    def setUp(self):
        self.c = main.app.test_client()

    def get(self, url, me):
        self.fake = Fake()
        with mock.patch.object(audit_routes, "_me", return_value=me), mock.patch.object(audit_routes, "query", self.fake.query):
            return self.c.get(url)

    def test_not_logged_in(self):
        for url in ("/api/audit", "/api/audit.csv"):
            self.assertEqual(self.get(url, None).status_code, 401, url)

    def test_only_the_admin_may_read_the_log(self):
        for url in ("/api/audit", "/api/audit.csv"):
            for role in ("Doctor", "Receptionist", "Patient", "Lab", "Pharmacist", "Billing", "Visitor"):
                self.assertEqual(self.get(url, user(role)).status_code, 403, (url, role))
                self.assertEqual(self.fake.calls, [], (url, role))        # a refused person never reaches the database

    def test_the_admin_gets_the_page(self):
        r = self.get("/api/audit", user("Admin"))
        self.assertEqual(r.status_code, 200)
        j = r.get_json()
        self.assertTrue(j["ok"])
        self.assertEqual([e["id"] for e in j["entries"]], [3, 2])
        self.assertEqual(j["tiles"], {"total": 120, "last24h": 9, "failedLogins24h": 2, "recordsOpened7d": 4, "needAttention7d": 6})
        self.assertEqual(j["people"], [{"id": 7, "name": "Amina Lin", "role": "Doctor"}])
        self.assertIn("signin", [c["key"] for c in j["categories"]])


class Entries(unittest.TestCase):
    def build(self, args=None, **kw):
        self.fake = Fake(**kw)
        with mock.patch.object(audit_routes, "query", self.fake.query):
            return audit_routes.build_page(args or {})

    def test_an_entry_has_a_readable_label_a_category_and_a_tone(self):
        e = self.build()["entries"]
        self.assertEqual((e[0]["label"], e[0]["category"], e[0]["tone"]), ("Opened diagnosis history", "records", "warn"))
        self.assertEqual((e[1]["label"], e[1]["category"], e[1]["tone"]), ("Failed sign-in", "signin", "bad"))
        self.assertEqual(e[1]["who"], "")                                   # a failed sign-in of an unknown address has no user
        self.assertEqual(e[0]["at"], "2026-11-27T09:30:05")

    def test_an_unknown_action_still_shows_as_words(self):
        self.assertEqual(audit_routes.label_of("NEW_THING_DONE"), "New thing done")
        self.assertEqual(audit_routes.category_of("NEW_THING_DONE"), "other")
        self.assertEqual(audit_routes.tone_of("NEW_THING_DONE"), "mute")

    def test_every_known_action_fits_the_column(self):
        for action in audit_routes.LABELS:
            self.assertLessEqual(len(action), 30, action)                   # audit_log.action is VARCHAR(30)

    def test_the_paging_is_clamped(self):
        j = self.build({"page": "999", "size": "50"}, total=120)
        self.assertEqual((j["page"], j["pages"], j["size"]), (3, 3, 50))
        self.assertTrue(self.fake.entries_call()[0].endswith("LIMIT 50 OFFSET 100"))
        j = self.build({"page": "-4", "size": "7"}, total=120)               # an odd size becomes 50, a negative page becomes 1
        self.assertEqual((j["page"], j["size"]), (1, 50))
        j = self.build({"page": "abc", "size": "x"}, total=0, rows=[])
        self.assertEqual((j["page"], j["pages"], j["entries"]), (1, 1, []))


class Filters(unittest.TestCase):
    def sql(self, args):
        where, params, used = audit_routes._filters(args)
        return where, params, used

    def test_no_filter_no_where(self):
        self.assertEqual(self.sql({}), ("", [], {}))

    def test_values_travel_as_parameters_never_inside_the_sql(self):
        evil = "x'; DROP TABLE audit_log; --"
        where, params, used = self.sql({"q": evil, "user": "7", "category": "lab", "from": "2026-11-01", "to": "2026-11-27"})
        self.assertNotIn("DROP", where)
        self.assertIn(evil, params)
        self.assertEqual(used["user"], 7)
        self.assertEqual(where.count("%s"), len(params))

    def test_the_end_day_is_included(self):
        _where, params, _used = self.sql({"to": "2026-11-27"})
        self.assertEqual(params, [dt.date(2026, 11, 28)])                    # "before the next day"

    def test_bad_input_is_ignored(self):
        where, params, used = self.sql({"category": "nonsense", "user": "7; DROP", "from": "27/11/2026", "to": "2026-13-45", "q": "   "})
        self.assertEqual((where, params, used), ("", [], {}))

    def test_a_category_uses_exact_prefixes_not_wildcards(self):
        where, params, _used = self.sql({"category": "lab"})
        self.assertNotIn("LIKE", where)
        self.assertEqual(params, [4, "LAB_"])

    def test_every_category_prefix_matches_a_real_action(self):
        for key, (_label, prefixes) in audit_routes.CATEGORIES.items():
            for p in prefixes:
                self.assertTrue(any(a.startswith(p) for a in audit_routes.LABELS), (key, p))


class Csv(unittest.TestCase):
    def setUp(self):
        self.c = main.app.test_client()
        self.written = []

    def get(self, rows, fail_log=False):
        fake = Fake(rows=rows)
        written = self.written

        class Cur:
            def execute(self, sql, params=None):
                written.append((sql, params))

        @contextmanager
        def tx():
            if fail_log:
                raise RuntimeError("audit table down")
            yield Cur()

        with mock.patch.object(audit_routes, "_me", return_value=user("Admin")), mock.patch.object(audit_routes, "query", fake.query), \
                mock.patch.object(audit_routes, "_transaction", tx):
            return self.c.get("/api/audit.csv?category=lab")

    def test_the_file_has_a_header_and_the_rows_and_is_a_download(self):
        r = self.get([entry(5, "LAB_RESULT", record="LR-3", table="lab_request")])
        self.assertEqual(r.status_code, 200)
        self.assertIn("attachment", r.headers["Content-Disposition"])
        self.assertTrue(r.headers["Content-Type"].startswith("text/csv"))
        lines = r.get_data(as_text=True).lstrip("\ufeff").splitlines()
        self.assertEqual(lines[0], "Entry,Date and time,Who,Role,Action,Meaning,Table,Record,Details")
        self.assertTrue(lines[1].startswith("5,2026-11-27 09:30:05,Amina Lin,Doctor,LAB_RESULT,Result entered,lab_request,LR-3"))

    def test_a_spreadsheet_formula_is_defused(self):
        r = self.get([entry(6, "PATIENT_UPDATE", details='=HYPERLINK("http://evil","x")')])
        self.assertIn("'=HYPERLINK", r.get_data(as_text=True))
        self.assertEqual(audit_routes._safe_cell("-1+1"), "'-1+1")
        self.assertEqual(audit_routes._safe_cell("normal"), "normal")
        self.assertEqual(audit_routes._safe_cell(None), "")

    def test_the_export_is_written_to_the_log(self):
        self.get([entry(5, "LAB_RESULT")])
        self.assertEqual(len(self.written), 1)
        sql, params = self.written[0]
        self.assertIn("INSERT INTO audit_log", sql)
        self.assertEqual(params[:3], (1, "AUDIT_EXPORT", "audit_log"))
        self.assertIn("1 rows", params[4])

    def test_no_log_entry_means_no_file(self):
        r = self.get([entry(5, "LAB_RESULT")], fail_log=True)
        self.assertEqual(r.status_code, 500)
        self.assertNotIn("Entry,Date", r.get_data(as_text=True))


class Page(unittest.TestCase):
    """The HTML page itself (read as text)."""
    def test_only_the_admin_may_open_the_page(self):
        text = (BASE / "audit.html").read_text(encoding="utf-8")
        self.assertEqual(re.search(r'<body[^>]*data-roles="([^"]*)"', text).group(1), "Admin")

    def test_the_admin_workspace_links_to_it(self):
        self.assertIn('href="audit.html"', (BASE / "admin.html").read_text(encoding="utf-8"))

    def test_the_page_is_served(self):
        self.assertEqual(main.app.test_client().get("/audit.html").status_code, 200)

    def test_the_page_never_puts_log_text_into_html_unescaped(self):
        text = (BASE / "audit.html").read_text(encoding="utf-8")
        for field in ("e.details", "e.label", "e.who", "e.record", "e.table", "e.role"):
            for m in re.finditer(re.escape(field), text):
                line = text[text.rfind("\n", 0, m.start()) + 1: text.find("\n", m.end())]
                self.assertTrue("esc(" + field in line or field + " ?" in line or field + " ||" in line or field + " &&" in line or field + ")" in line,
                                "not escaped: " + line.strip())


if __name__ == "__main__":
    unittest.main()
