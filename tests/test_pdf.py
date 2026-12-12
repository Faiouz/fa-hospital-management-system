"""Checks for the PDF documents (prescription and invoice). No database is needed: the database calls are replaced by small fake answers."""
import datetime as dt
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("FA_DB_PASSWORD", "only-for-tests")
os.environ.setdefault("FA_SECRET_KEY", "x" * 40)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import main                                                  # noqa: E402
import pdf_routes                                            # noqa: E402

def user(role, uid=7):
    return {"user_id": uid, "first_name": "Test", "last_name": "User", "role": role}


class Fake:
    """Replaces query() and execute(). Remembers every call. 'found' = False makes the main row missing."""
    def __init__(self, found=True, desc="Consultation"):
        self.found, self.desc, self.calls, self.audit = found, desc, [], []

    def query(self, sql, params=None):
        self.calls.append((sql, list(params or [])))
        if "FROM prescription r" in sql:
            return [{"prescription_id": 9, "status": "Issued", "issued_at": dt.datetime(2026, 11, 1, 10, 0), "dispensed_at": None,
                     "patient_code": "PT-2026-0005", "full_name": "Amara Osei", "date_of_birth": dt.date(1990, 1, 2), "gender": "Female",
                     "doctor": "Dr. Amina Lin", "specialty": "Cardiology"}] if self.found else []
        if "FROM prescription_item" in sql:
            return [{"name": "Amoxicillin", "strength": "500 mg", "dosage": "1 tablet, 3 times a day", "duration_days": 5, "quantity": 15}]
        if "FROM v_invoice_balance" in sql:
            return [{"invoice_id": 3, "invoice_no": "INV-2026-0003", "status": "Part paid", "total_cents": 5000, "paid_cents": 2000,
                     "balance_cents": 3000, "issued_at": dt.datetime(2026, 11, 1, 12, 0), "patient_code": "PT-2026-0005",
                     "full_name": "Amara Osei"}] if self.found else []
        if "FROM invoice_item" in sql:
            return [{"description": self.desc, "quantity": 1, "unit_price_cents": 5000}]
        if "FROM payment" in sql:
            return [{"amount_cents": 2000, "method": "Cash", "paid_at": dt.datetime(2026, 11, 1, 13, 0)}]
        return []

    def execute(self, sql, params=None):
        self.audit.append(params)


class Pdf(unittest.TestCase):
    def setUp(self):
        self.c = main.app.test_client()

    def get(self, url, me, fake=None):
        fake = fake or Fake()
        self.fake = fake
        with mock.patch.object(pdf_routes, "_me", return_value=me), mock.patch.object(pdf_routes, "query", fake.query), \
                mock.patch.object(pdf_routes, "execute", fake.execute):
            return self.c.get(url)

    def test_not_logged_in(self):
        self.assertEqual(self.get("/api/prescriptions/9/pdf", None).status_code, 401)
        self.assertEqual(self.get("/api/billing/3/pdf", None).status_code, 401)

    def test_roles_that_must_not_get_a_prescription(self):
        for role in ("Lab", "Receptionist", "Billing", "Visitor"):
            self.assertEqual(self.get("/api/prescriptions/9/pdf", user(role)).status_code, 403, role)

    def test_roles_that_must_not_get_an_invoice(self):
        for role in ("Lab", "Receptionist", "Doctor", "Pharmacist", "Visitor"):
            self.assertEqual(self.get("/api/billing/3/pdf", user(role)).status_code, 403, role)

    def test_prescription_is_a_pdf_that_opens_in_the_browser(self):
        r = self.get("/api/prescriptions/9/pdf", user("Pharmacist"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.mimetype, "application/pdf")
        self.assertTrue(r.data.startswith(b"%PDF"))
        self.assertIn("inline", r.headers["Content-Disposition"])

    def test_invoice_is_a_pdf(self):
        for role in ("Billing", "Admin", "Patient"):
            r = self.get("/api/billing/3/pdf", user(role))
            self.assertEqual(r.status_code, 200, role)
            self.assertTrue(r.data.startswith(b"%PDF"))
            self.assertIn("Invoice-INV-2026-0003.pdf", r.headers["Content-Disposition"])

    def test_doctor_query_is_limited_to_own_prescriptions(self):
        self.get("/api/prescriptions/9/pdf", user("Doctor", uid=42))
        sql, args = self.fake.calls[0]
        self.assertIn("s.user_id = %s", sql)
        self.assertEqual(args, [9, 42])

    def test_patient_query_is_limited_to_own_documents(self):
        self.get("/api/prescriptions/9/pdf", user("Patient", uid=77))
        sql, args = self.fake.calls[0]
        self.assertIn("p.user_id = %s", sql)
        self.assertEqual(args, [9, 77])
        self.get("/api/billing/3/pdf", user("Patient", uid=77))
        sql, args = self.fake.calls[0]
        self.assertIn("p.user_id = %s", sql)
        self.assertEqual(args, [3, 77])

    def test_staff_roles_are_not_limited_by_user(self):
        self.get("/api/billing/3/pdf", user("Billing", uid=5))
        sql, args = self.fake.calls[0]
        self.assertNotIn("p.user_id", sql)
        self.assertEqual(args, [3])

    def test_someone_elses_or_missing_document_is_just_not_found(self):
        r = self.get("/api/prescriptions/9/pdf", user("Patient"), Fake(found=False))
        self.assertEqual(r.status_code, 404)
        self.assertEqual(self.get("/api/billing/3/pdf", user("Patient"), Fake(found=False)).status_code, 404)
        self.assertEqual(self.fake.audit, [])            # nothing was opened, so nothing is logged

    def test_every_opened_pdf_is_written_to_the_audit_log(self):
        self.get("/api/prescriptions/9/pdf", user("Doctor", uid=42))
        self.assertEqual(self.fake.audit, [(42, "prescription", "9", "Doctor")])
        self.get("/api/billing/3/pdf", user("Billing", uid=5))
        self.assertEqual(self.fake.audit, [(5, "invoice", "3", "Billing")])

    def test_a_logging_problem_does_not_block_the_pdf(self):
        def broken(sql, params=None):
            raise RuntimeError("audit table down")
        fake = Fake()
        with mock.patch.object(pdf_routes, "_me", return_value=user("Billing")), mock.patch.object(pdf_routes, "query", fake.query), \
                mock.patch.object(pdf_routes, "execute", broken):
            self.assertEqual(self.c.get("/api/billing/3/pdf").status_code, 200)

    def test_markup_and_foreign_letters_in_text_do_not_break_the_pdf(self):
        r = self.get("/api/billing/3/pdf", user("Billing"), Fake(desc="<b>Bold</b> & <para> \u4e2d\u6587 \u0627\u0644\u0639\u0631\u0628\u064a\u0629 caf\u00e9"))
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data.startswith(b"%PDF"))

    def test_text_helper(self):
        self.assertEqual(pdf_routes._txt("<b>&"), "&lt;b&gt;&amp;")
        self.assertEqual(pdf_routes._txt("caf\u00e9"), "caf\u00e9")
        self.assertEqual(pdf_routes._txt("\u4e2d"), "?")
        self.assertEqual(pdf_routes._txt(None), "")
        self.assertEqual(pdf_routes._money(4050), "$40.50")


if __name__ == "__main__":
    unittest.main()
