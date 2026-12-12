"""Checks for the bell icon (notifications). No database is needed: the database is replaced by small fakes."""
import datetime as dt
import os
import re
import sys
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

import pymysql

os.environ.setdefault("FA_DB_PASSWORD", "only-for-tests")
os.environ.setdefault("FA_SECRET_KEY", "x" * 40)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import main                                                  # noqa: E402,F401
import lab_routes                                            # noqa: E402
import notification_routes as nr                             # noqa: E402
import pharmacy_routes                                       # noqa: E402

BASE = Path(__file__).resolve().parent.parent


def user(role, uid=7):
    return {"user_id": uid, "first_name": "Test", "last_name": "User", "role": role}


class FakeCursor:
    """Remembers every statement. 'answers' maps a piece of SQL to the row fetchone() must give next."""
    def __init__(self, answers):
        self.answers, self.calls, self._row, self.lastrowid = answers, [], None, 55

    def execute(self, sql, params=None):
        self.calls.append((sql, tuple(params or ())))
        self._row = next((v for k, v in self.answers.items() if k in sql), None)

    def executemany(self, sql, rows):
        self.calls.append((sql, tuple(rows)))

    def fetchone(self):
        return self._row

    def fetchall(self):
        return self._row if isinstance(self._row, list) else []

    def inserts(self):
        return [c for c in self.calls if "INSERT INTO notification" in c[0]]


def fake_transaction(cur):
    @contextmanager
    def tx():
        yield cur
    return tx


class Bell(unittest.TestCase):
    def setUp(self):
        self.c = main.app.test_client()

    # ---- reading and marking ----
    def test_not_logged_in(self):
        with mock.patch.object(nr, "_me", return_value=None):
            self.assertEqual(self.c.get("/api/notifications").status_code, 401)
            self.assertEqual(self.c.post("/api/notifications/read", json={}).status_code, 401)

    def test_list_is_only_my_own(self):
        seen = []

        def fake_query(sql, params=None):
            seen.append((sql, list(params or [])))
            if "COUNT(*)" in sql:
                return [{"n": 2}]
            return [{"notification_id": 4, "kind": "lab_result", "message": "Result ready: CBC", "link": "lab.html",
                     "is_read": 0, "created_at": dt.datetime(2026, 11, 25, 9, 0)}]
        with mock.patch.object(nr, "_me", return_value=user("Doctor", 31)), mock.patch.object(nr, "query", fake_query):
            r = self.c.get("/api/notifications")
        d = r.get_json()
        self.assertTrue(d["ok"])
        self.assertEqual((d["unread"], len(d["items"]), d["items"][0]["read"]), (2, 1, False))
        for sql, params in seen:
            self.assertIn("user_id = %s", sql)
            self.assertEqual(params[0], 31)

    def test_missing_table_does_not_break_the_page(self):
        def boom(sql, params=None):
            raise pymysql.err.ProgrammingError(1146, "no such table")
        with mock.patch.object(nr, "_me", return_value=user("Doctor")), mock.patch.object(nr, "query", boom):
            d = self.c.get("/api/notifications").get_json()
        self.assertEqual((d["ok"], d["unread"], d["items"]), (True, 0, []))

    def test_mark_one_and_mark_all_only_touch_my_rows(self):
        calls = []
        with mock.patch.object(nr, "_me", return_value=user("Pharmacist", 12)), \
                mock.patch.object(nr, "execute", lambda sql, params=None: calls.append((sql, tuple(params)))):
            self.assertEqual(self.c.post("/api/notifications/read", json={"id": 5}).status_code, 200)
            self.assertEqual(self.c.post("/api/notifications/read", json={}).status_code, 200)
            self.assertEqual(self.c.post("/api/notifications/read", json={"id": "abc"}).status_code, 400)
        self.assertEqual(calls[0][1], (5, 12))
        self.assertEqual(calls[1][1], (12,))
        for sql, _ in calls:
            self.assertIn("user_id = %s", sql)

    # ---- the helpers ----
    def test_helpers_survive_a_missing_table(self):
        class Broken(FakeCursor):
            def execute(self, sql, params=None):
                raise pymysql.err.ProgrammingError(1146, "no such table")
        nr.notify_user(Broken({}), 1, "x", "y")
        nr.notify_role(Broken({}), "Pharmacist", "x", "y")

    def test_helpers_do_not_hide_other_database_errors(self):
        class Dead(FakeCursor):
            def execute(self, sql, params=None):
                raise pymysql.err.OperationalError(1213, "deadlock")
        with self.assertRaises(pymysql.err.OperationalError):
            nr.notify_user(Dead({}), 1, "x", "y")

    # ---- the two triggers ----
    def test_lab_result_notifies_the_doctor_who_asked(self):
        cur = FakeCursor({"FROM lab_request r JOIN lab_test t": {"lab_request_id": 3, "status": "In analysis", "patient_code": "PT-1", "test": "CBC"},
                          "JOIN staff s ON s.staff_id = r.requested_by": {"doctor_user": 31, "full_name": "Amara Osei"}})
        with mock.patch.object(lab_routes, "_me", return_value=user("Lab")), \
                mock.patch.object(lab_routes, "_transaction", fake_transaction(cur)), \
                mock.patch.object(lab_routes, "_labs", return_value=[]), mock.patch.object(lab_routes, "_tests", return_value=[]):
            r = self.c.post("/api/labs/3/result", json={"result": "Hemoglobin 9.1 g/dL secret-value", "abnormal": True})
        self.assertEqual(r.status_code, 200)
        ins = cur.inserts()
        self.assertEqual(len(ins), 1)
        params = ins[0][1]
        self.assertEqual(params[0], 31)                              # the doctor who requested it, nobody else
        self.assertEqual(params[1], "lab_result")
        self.assertIn("CBC", params[2])
        self.assertIn("Amara Osei", params[2])
        self.assertIn("abnormal", params[2])
        self.assertNotIn("secret-value", params[2])                  # the result text never goes into a notification

    def test_no_notification_when_the_result_is_refused(self):
        cur = FakeCursor({"FROM lab_request r JOIN lab_test t": {"lab_request_id": 3, "status": "Requested", "patient_code": "PT-1", "test": "CBC"}})
        with mock.patch.object(lab_routes, "_me", return_value=user("Lab")), \
                mock.patch.object(lab_routes, "_transaction", fake_transaction(cur)), \
                mock.patch.object(lab_routes, "_labs", return_value=[]):
            r = self.c.post("/api/labs/3/result", json={"result": "fine"})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(cur.inserts(), [])

    def test_new_test_request_notifies_every_lab_technician(self):
        cur = FakeCursor({"FROM staff s JOIN doctor d": {"staff_id": 2},
                          "SELECT lab_test_id, name FROM lab_test": {"lab_test_id": 1, "name": "CBC"},
                          "SELECT patient_id, patient_code": {"patient_id": 4, "patient_code": "PT-9", "full_name": "Raj Patel", "status": "Active"},
                          "FROM lab_request WHERE patient_id": None})
        with mock.patch.object(lab_routes, "_me", return_value=user("Doctor")), \
                mock.patch.object(lab_routes, "_transaction", fake_transaction(cur)), \
                mock.patch.object(lab_routes, "_labs", return_value=[]), mock.patch.object(lab_routes, "_tests", return_value=[]):
            r = self.c.post("/api/labs", json={"testId": 1, "patientId": "PT-9"})
        self.assertEqual(r.status_code, 200, r.get_json())
        ins = cur.inserts()
        self.assertEqual(len(ins), 1)
        sql, params = ins[0]
        self.assertIn("r.name = %s", sql)
        self.assertIn("Lab", params)
        self.assertTrue(any("CBC" in str(p) and "Raj Patel" in str(p) for p in params))

    def test_duplicate_test_request_sends_no_notification(self):
        cur = FakeCursor({"FROM staff s JOIN doctor d": {"staff_id": 2},
                          "SELECT lab_test_id, name FROM lab_test": {"lab_test_id": 1, "name": "CBC"},
                          "SELECT patient_id, patient_code": {"patient_id": 4, "patient_code": "PT-9", "full_name": "Raj Patel", "status": "Active"},
                          "FROM lab_request WHERE patient_id": {"x": 1}})
        with mock.patch.object(lab_routes, "_me", return_value=user("Doctor")), \
                mock.patch.object(lab_routes, "_transaction", fake_transaction(cur)), \
                mock.patch.object(lab_routes, "_labs", return_value=[]):
            r = self.c.post("/api/labs", json={"testId": 1, "patientId": "PT-9"})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(cur.inserts(), [])

    def test_new_prescription_notifies_every_pharmacist(self):
        today = dt.date.today()
        cur = FakeCursor({"FROM staff s JOIN doctor x": {"staff_id": 2},
                          "FROM appointment a JOIN patient p": {"appointment_id": 8, "appointment_date": today, "status": "In consultation",
                                                                "doctor_id": 2, "patient_id": 4, "patient_code": "PT-9", "full_name": "Raj Patel"},
                          "MAX(consultation_id)": {"c": 6},
                          "FROM medication WHERE medication_id IN": [{"medication_id": 1, "name": "Amoxicillin", "strength": "500 mg", "expiry_date": None}]})
        # fetchall() must give the medicine rows
        cur.fetchall = lambda: [{"medication_id": 1, "name": "Amoxicillin", "strength": "500 mg", "expiry_date": None}]
        body = {"visit": "AP-1", "items": [{"medId": 1, "dosage": "1 tablet, 3 times a day", "qty": 15, "days": 5}]}
        with mock.patch.object(pharmacy_routes, "_me", return_value=user("Doctor")), \
                mock.patch.object(pharmacy_routes, "_transaction", fake_transaction(cur)), \
                mock.patch.object(pharmacy_routes, "_meds", return_value=[]), mock.patch.object(pharmacy_routes, "_rx", return_value=[]):
            r = self.c.post("/api/prescriptions", json=body)
        self.assertEqual(r.status_code, 200, r.get_json())
        ins = cur.inserts()
        self.assertEqual(len(ins), 1)
        sql, params = ins[0]
        self.assertIn("r.name = %s", sql)
        self.assertIn("Pharmacist", params)                          # every active pharmacist, chosen by role
        self.assertTrue(any("Raj Patel" in str(p) for p in params))
        self.assertNotIn("1 tablet", " ".join(map(str, params)))      # no doses in a notification


class Pages(unittest.TestCase):
    """The bell is on the two desks and loads in the right order."""
    def test_pages_load_the_bell(self):
        for page in ("doctor.html", "pharmacy-desk.html", "lab-desk.html", "lab.html"):
            html = (BASE / page).read_text(encoding="utf-8")
            self.assertIn('static/notify.css', html, page)
            self.assertLess(html.index("static/auth.js"), html.index("static/notify.js"), page)
            self.assertTrue("dr-top-right" in html or 'class="topbar"' in html, page)

    def test_admin_has_a_bell_for_leave_messages(self):
        js = (BASE / "static" / "notify.js").read_text(encoding="utf-8")
        self.assertNotIn("role === 'Admin'", js)                               # nobody is shut out of the bell
        html = (BASE / "admin.html").read_text(encoding="utf-8")
        self.assertIn("static/notify.css", html)
        self.assertLess(html.index("static/auth.js"), html.index("static/notify.js"))
        self.assertIn("dr-top-right", html)                                    # the place the bell is put in

    def test_bell_script_never_writes_html_from_the_server(self):
        js = (BASE / "static" / "notify.js").read_text(encoding="utf-8")
        self.assertNotIn("innerHTML = n.", js)
        self.assertIn("textContent = n.message", js)
        self.assertTrue(re.search(r"\^\[A-Za-z0-9_-\]\+\\\.html\$", js))     # only plain page names are followed as links


if __name__ == "__main__":
    unittest.main()
