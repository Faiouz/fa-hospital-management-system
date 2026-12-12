"""Checks for the patient portal. No database is needed: the database calls are replaced by small fake answers."""
import datetime as dt
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("FA_DB_PASSWORD", "only-for-tests")
os.environ.setdefault("FA_SECRET_KEY", "x" * 40)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import main


























#

































































































































































































































## noqa: E402
import portal_routes                                         # noqa: E402

PATIENT = {"user_id": 7, "first_name": "Amara", "last_name": "Osei", "role": "Patient"}
DOCTOR = {"user_id": 2, "first_name": "Amina", "last_name": "Lin", "role": "Doctor"}


def fake_query(sql, params=None):
    """Answers each query of the portal with one small row, and remembers which patient was asked for."""
    fake_query.calls.append((sql, params))
    if "FROM patient WHERE user_id" in sql:
        return [{"patient_id": 5, "patient_code": "PT-2026-0005", "full_name": "Amara Osei", "date_of_birth": dt.date(1990, 1, 2),
                 "gender": "Female", "blood_group": "O+", "phone": "+123", "email": "a@b.co"}]
    if "FROM consultation" in sql:
        return [{"record_code": "C1", "d": dt.date(2026, 11, 1), "t": dt.timedelta(hours=9), "reason": "Cough", "diagnosis": "Bronchitis",
                 "treatment": "Rest", "follow_up_date": None, "doctor": "Dr. Amina Lin", "diagnosis_code": "J20", "diagnosis_title": "Acute bronchitis",
                 "systolic": 120, "diastolic": 80, "weight_kg": 60.5, "temperature_c": 36.8, "pulse": 72}]
    if "FROM lab_request" in sql:
        return [{"id": 1, "name": "Blood count", "status": "Result ready", "is_abnormal": 1, "result_text": "High", "requested_at": dt.datetime(2026, 11, 1, 9, 0),
                 "resulted_at": dt.datetime(2026, 11, 1, 11, 0)},
                {"id": 2, "name": "Urine test", "status": "In analysis", "is_abnormal": 1, "result_text": "SECRET-DRAFT", "requested_at": dt.datetime(2026, 11, 2, 9, 0),
                 "resulted_at": None}]
    if "FROM prescription p" in sql:
        return [{"id": 9, "status": "Issued", "issued_at": dt.datetime(2026, 11, 1, 10, 0), "dispensed_at": None, "doctor": "Dr. Amina Lin"}]
    if "FROM prescription_item" in sql:
        return [{"id": 9, "medicine": "Amoxicillin 500 mg", "dosage": "1 tablet, 3 times a day", "duration_days": 5, "quantity": 15}]
    if "FROM v_invoice_balance" in sql:
        return [{"id": 3, "invoice_no": "INV-3", "status": "Part paid", "total_cents": 5000, "paid_cents": 2000, "balance_cents": 3000,
                 "issued_at": dt.datetime(2026, 11, 1, 12, 0)}]
    if "FROM invoice_item" in sql:
        return [{"id": 3, "description": "Consultation", "quantity": 1, "unit_price_cents": 5000}]
    return []


class Portal(unittest.TestCase):
    def setUp(self):
        fake_query.calls = []
        self.c = main.app.test_client()

    def get(self, me):
        with mock.patch.object(portal_routes, "_me", return_value=me), mock.patch.object(portal_routes, "query", fake_query):
            return self.c.get("/api/portal")

    def test_not_logged_in(self):
        self.assertEqual(self.get(None).status_code, 401)

    def test_staff_cannot_use_the_portal(self):
        self.assertEqual(self.get(DOCTOR).status_code, 403)

    def test_patient_gets_their_records(self):
        r = self.get(PATIENT)
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertTrue(d["linked"])
        self.assertEqual(d["profile"]["code"], "PT-2026-0005")
        self.assertEqual(d["visits"][0]["diagnosis"], "Bronchitis")
        self.assertEqual(d["visits"][0]["time"], "09:00")
        self.assertIn("vitals", d["visits"][0])
        self.assertEqual(d["visits"][0]["vitals"]["systolic"], 120)
        self.assertEqual(d["visits"][0]["diagnosisCode"], "J20")
        self.assertEqual(d["visits"][0]["diagnosisTitle"], "Acute bronchitis")
        self.assertEqual(d["prescriptions"][0]["items"][0]["medicine"], "Amoxicillin 500 mg")
        self.assertEqual(d["invoices"][0]["balance"], 3000)
        self.assertEqual(d["invoices"][0]["id"], 3)            # the page needs it to open the PDF of this bill
        self.assertEqual(d["invoices"][0]["items"][0]["description"], "Consultation")

    def test_unfinished_lab_result_is_hidden(self):
        labs = self.get(PATIENT).get_json()["labs"]
        self.assertEqual(labs[0]["result"], "High")
        self.assertEqual(labs[1]["result"], "")                         # still in analysis: nothing shown
        self.assertFalse(labs[1]["abnormal"])

    def test_every_query_is_limited_to_this_patient(self):
        self.get(PATIENT)
        for sql, params in fake_query.calls:
            if "FROM patient WHERE" in sql:
                self.assertEqual(params, (7,))                          # found through the logged-in account
            elif "_item" not in sql:
                self.assertEqual(params, (5,))                          # and every other query uses that patient only

    def test_account_without_patient_record(self):
        with mock.patch.object(portal_routes, "_me", return_value=PATIENT), mock.patch.object(portal_routes, "query", lambda s, p=None: []):
            d = self.c.get("/api/portal").get_json()
        self.assertEqual((d["ok"], d["linked"]), (True, False))


if __name__ == "__main__":
    unittest.main()
