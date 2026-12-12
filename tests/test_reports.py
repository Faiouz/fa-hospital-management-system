"""Checks for the Admin report numbers. No database is needed: the database calls are replaced by small fake answers."""
import datetime as dt
import os
import sys
import unittest
from decimal import Decimal
from pathlib import Path
from unittest import mock

os.environ.setdefault("FA_DB_PASSWORD", "only-for-tests")
os.environ.setdefault("FA_SECRET_KEY", "x" * 40)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import main                                                  # noqa: E402
import report_routes                                         # noqa: E402

TODAY = dt.date(2026, 11, 22)


def user(role):
    return {"user_id": 1, "first_name": "Test", "last_name": "User", "role": role}


class Fake:
    """Answers each of the report queries with a few rows (a real database returns dates, and SUM() as Decimal)."""
    def __init__(self):
        self.calls = []

    def query(self, sql, params=None):
        self.calls.append((sql, params))
        if "FROM consultation c" in sql:
            return [{"code": "I10", "title": "Essential (primary) hypertension", "visits": 7}]
        if "JOIN staff s" in sql:
            return [{"name": "Dr. Amina Lin", "n": 9}, {"name": "Dr. Karim Haddad", "n": 4}]
        if "FROM appointment" in sql:
            return [{"d": dt.date(2026, 11, 20), "n": 3}, {"d": dt.date(2026, 11, 22), "n": 5}]
        if "FROM payment" in sql:
            return [{"d": dt.date(2026, 11, 20), "cents": Decimal("12000")}, {"d": dt.date(2026, 11, 22), "cents": Decimal("3000")}]
        if "v_invoice_balance" in sql:
            return [{"cents": Decimal("4750")}]
        if "COUNT(*) AS n FROM medication" in sql:
            return [{"n": 1}]
        if "FROM medication" in sql:
            return [{"name": "Ibuprofen", "strength": "200 mg", "stock_qty": 18, "reorder_level": 50}]
        return []


class Reports(unittest.TestCase):
    def setUp(self):
        self.c = main.app.test_client()

    def get(self, me):
        self.fake = Fake()
        with mock.patch.object(report_routes, "_me", return_value=me), mock.patch.object(report_routes, "query", self.fake.query):
            return self.c.get("/api/reports")

    def test_not_logged_in(self):
        self.assertEqual(self.get(None).status_code, 401)

    def test_only_the_admin_may_see_the_reports(self):
        for role in ("Doctor", "Receptionist", "Patient", "Lab", "Pharmacist", "Billing", "Visitor"):
            self.assertEqual(self.get(user(role)).status_code, 403, role)
            self.assertEqual(self.fake.calls, [], role)        # a refused person never reaches the database
        self.assertEqual(self.get(user("Admin")).status_code, 200)

    def test_days_are_complete_oldest_first_and_filled_with_zero(self):
        with mock.patch.object(report_routes, "query", Fake().query):
            r = report_routes.build_report(TODAY)
        self.assertEqual(len(r["days"]), 14)
        self.assertEqual(r["days"][0]["date"], "2026-11-09")
        self.assertEqual(r["days"][-1]["date"], "2026-11-22")
        by = {d["date"]: d for d in r["days"]}
        self.assertEqual(by["2026-11-20"], {"date": "2026-11-20", "visits": 3, "revenue": 12000})
        self.assertEqual(by["2026-11-22"], {"date": "2026-11-22", "visits": 5, "revenue": 3000})
        self.assertEqual(by["2026-11-21"], {"date": "2026-11-21", "visits": 0, "revenue": 0})      # no data = 0, not missing

    def test_totals_and_other_numbers(self):
        with mock.patch.object(report_routes, "query", Fake().query):
            r = report_routes.build_report(TODAY)
        self.assertEqual((r["visitsTotal"], r["revenueTotal"], r["outstanding"], r["expired"]), (8, 15000, 4750, 1))
        self.assertEqual(r["lowStock"], [{"name": "Ibuprofen 200 mg", "qty": 18, "reorder": 50}])
        self.assertEqual(r["doctors"], [{"name": "Dr. Amina Lin", "visits": 9}, {"name": "Dr. Karim Haddad", "visits": 4}])
        self.assertEqual(r["commonDiagnoses"], [{"code": "I10", "title": "Essential (primary) hypertension", "visits": 7}])
        self.assertIsInstance(r["revenueTotal"], int)          # JSON must get numbers, not Decimal

    def test_the_periods_are_sent_to_the_database_as_parameters(self):
        fake = Fake()
        with mock.patch.object(report_routes, "query", fake.query):
            report_routes.build_report(TODAY)
        visit_sql, visit_args = [c for c in fake.calls if "FROM appointment WHERE" in c[0]][0]
        self.assertEqual(visit_args, (dt.date(2026, 11, 9), TODAY))
        doc_sql, doc_args = [c for c in fake.calls if "JOIN staff s" in c[0]][0]
        self.assertEqual(doc_args, (dt.date(2026, 10, 24), TODAY))          # 30 days, today included
        for sql, _ in fake.calls:
            self.assertNotIn("2026", sql)                      # no value is pasted into the SQL text

    def test_no_patient_data_in_the_answer(self):
        r = self.get(user("Admin")).get_json()
        self.assertEqual(sorted(r), sorted(["ok", "days", "visitsTotal", "revenueTotal", "outstanding", "lowStock", "expired",
                                            "doctors", "commonDiagnoses", "chartDays", "doctorDays"]))

    def test_empty_database_gives_zeros_not_errors(self):
        with mock.patch.object(report_routes, "query", lambda sql, params=None: []):
            r = report_routes.build_report(TODAY)
        self.assertEqual((r["visitsTotal"], r["revenueTotal"], r["outstanding"], r["expired"]), (0, 0, 0, 0))
        self.assertEqual((r["lowStock"], r["doctors"]), ([], []))
        self.assertEqual(len(r["days"]), 14)


class ReportsPage(unittest.TestCase):
    """The page itself: who may open it, and that it asks the server for the numbers."""
    def test_only_the_admin_may_open_the_page_and_it_reads_the_reports_api(self):
        import re
        html = (Path(__file__).resolve().parent.parent / "reports.html").read_text(encoding="utf-8")
        self.assertEqual(re.search(r'<body[^>]*data-roles="([^"]*)"', html).group(1).split(), ["Admin"])
        self.assertIn("api/reports", html)
        self.assertNotIn("sessionStorage", html.split("<script>")[-1].split("</script>")[0])      # the numbers come from the server only


if __name__ == "__main__":
    unittest.main()
