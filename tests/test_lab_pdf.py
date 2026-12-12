"""Checks for the lab result PDF and the "Download PDF" option. No database is needed: the database is replaced by a small fake."""
import datetime as dt
import os
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("FA_DB_PASSWORD", "only-for-tests")
os.environ.setdefault("FA_SECRET_KEY", "x" * 40)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import main                                                  # noqa: E402
import pdf_routes                                            # noqa: E402

BASE = Path(__file__).resolve().parent.parent


def user(role, uid=7):
    return {"user_id": uid, "first_name": "Test", "last_name": "User", "role": role}


class Fake:
    def __init__(self, found=True, text="Hemoglobin 9.1 g/dL", abnormal=True):
        self.found, self.text, self.abnormal, self.calls, self.audit = found, text, abnormal, [], []

    def query(self, sql, params=None):
        self.calls.append((sql, list(params or [])))
        if "FROM lab_request r" not in sql or not self.found:
            return []
        return [{"lab_request_id": 3, "requested_at": dt.datetime(2026, 11, 24, 8, 0), "resulted_at": dt.datetime(2026, 11, 25, 9, 30),
                 "result_text": self.text, "is_abnormal": self.abnormal, "test": "Complete blood count", "patient_code": "PT-2026-0005",
                 "full_name": "Amara Osei", "date_of_birth": dt.date(1990, 1, 2), "gender": "Female", "doctor": "Dr. Amina Lin"}]

    def execute(self, sql, params=None):
        self.audit.append(params)


class LabPdf(unittest.TestCase):
    def setUp(self):
        self.c = main.app.test_client()

    def get(self, url, me, fake=None):
        self.fake = fake or Fake()
        with mock.patch.object(pdf_routes, "_me", return_value=me), mock.patch.object(pdf_routes, "query", self.fake.query), \
                mock.patch.object(pdf_routes, "execute", self.fake.execute):
            return self.c.get(url)

    def test_not_logged_in(self):
        self.assertEqual(self.get("/api/labs/3/pdf", None).status_code, 401)

    def test_roles_that_must_not_get_a_lab_result(self):
        for role in ("Pharmacist", "Receptionist", "Billing", "Visitor"):
            self.assertEqual(self.get("/api/labs/3/pdf", user(role)).status_code, 403, role)

    def test_allowed_roles_get_a_pdf(self):
        for role in ("Admin", "Doctor", "Lab", "Patient"):
            r = self.get("/api/labs/3/pdf", user(role))
            self.assertEqual(r.status_code, 200, role)
            self.assertEqual(r.mimetype, "application/pdf")
            self.assertTrue(r.data.startswith(b"%PDF"))
            self.assertIn("Lab-Result-3.pdf", r.headers["Content-Disposition"])

    def test_opens_in_the_browser_unless_download_is_asked(self):
        self.assertTrue(self.get("/api/labs/3/pdf", user("Lab")).headers["Content-Disposition"].startswith("inline"))
        self.assertTrue(self.get("/api/labs/3/pdf?download=1", user("Lab")).headers["Content-Disposition"].startswith("attachment"))
        self.assertTrue(self.get("/api/labs/3/pdf?download=yes", user("Lab")).headers["Content-Disposition"].startswith("inline"))

    def test_download_option_works_for_prescriptions_and_invoices_too(self):
        rx = {"prescription_id": 9, "status": "Issued", "issued_at": dt.datetime(2026, 11, 1, 10, 0), "dispensed_at": None,
              "patient_code": "PT-1", "full_name": "A B", "date_of_birth": dt.date(1990, 1, 2), "gender": "F", "doctor": "Dr. X", "specialty": ""}

        def q(sql, params=None):
            return [rx] if "FROM prescription r" in sql else []
        with mock.patch.object(pdf_routes, "_me", return_value=user("Pharmacist")), mock.patch.object(pdf_routes, "query", q), \
                mock.patch.object(pdf_routes, "execute", lambda *a, **k: None):
            r = self.c.get("/api/prescriptions/9/pdf?download=1")
            self.assertTrue(r.headers["Content-Disposition"].startswith("attachment"))
            self.assertTrue(self.c.get("/api/prescriptions/9/pdf").headers["Content-Disposition"].startswith("inline"))

    def test_only_a_finished_result_can_be_printed(self):
        self.get("/api/labs/3/pdf", user("Lab"))
        sql, _ = self.fake.calls[0]
        self.assertIn("r.status = 'Result ready'", sql)

    def test_doctor_gets_only_tests_they_requested(self):
        self.get("/api/labs/3/pdf", user("Doctor", uid=42))
        sql, args = self.fake.calls[0]
        self.assertIn("s.user_id = %s", sql)
        self.assertEqual(args, [3, 42])

    def test_patient_gets_only_their_own_results(self):
        self.get("/api/labs/3/pdf", user("Patient", uid=77))
        sql, args = self.fake.calls[0]
        self.assertIn("p.user_id = %s", sql)
        self.assertEqual(args, [3, 77])

    def test_lab_and_admin_are_not_limited_by_user(self):
        for role in ("Lab", "Admin"):
            self.get("/api/labs/3/pdf", user(role, uid=5))
            sql, args = self.fake.calls[0]
            self.assertNotIn("user_id = %s", sql)
            self.assertEqual(args, [3])

    def test_someone_elses_or_unfinished_or_missing_result_is_just_not_found(self):
        r = self.get("/api/labs/3/pdf", user("Patient"), Fake(found=False))
        self.assertEqual(r.status_code, 404)
        self.assertEqual(self.fake.audit, [])               # nothing was opened, so nothing is logged

    def test_every_opened_lab_pdf_is_written_to_the_audit_log(self):
        self.get("/api/labs/3/pdf", user("Doctor", uid=42))
        self.assertEqual(self.fake.audit, [(42, "lab_request", "3", "Doctor")])

    def test_content_of_the_document(self):
        captured = {}
        real = pdf_routes._build

        def spy(title, label, number, who, body, note=""):
            captured.update(title=title, number=number, who=dict(who), note=note)
            return real(title, label, number, who, body, note)
        with mock.patch.object(pdf_routes, "_build", spy):
            self.get("/api/labs/3/pdf", user("Lab"), Fake(abnormal=True))
        self.assertEqual(captured["title"], "Laboratory result")
        self.assertEqual(captured["who"]["Patient"], "Amara Osei")
        self.assertEqual(captured["who"]["Test"], "Complete blood count")
        self.assertIn("ABNORMAL", captured["who"]["Flag"])
        self.assertIn("abnormal", captured["note"])
        with mock.patch.object(pdf_routes, "_build", spy):
            self.get("/api/labs/3/pdf", user("Lab"), Fake(abnormal=False))
        self.assertNotIn("ABNORMAL", captured["who"]["Flag"])

    def test_odd_text_in_a_result_does_not_break_the_pdf(self):
        nasty = "<b>Bold</b> & <para> line one\r\nline two\n\n\u4e2d\u6587 \u0627\u0644\u0639\u0631\u0628\u064a\u0629 caf\u00e9 " + "x" * 1900
        r = self.get("/api/labs/3/pdf", user("Lab"), Fake(text=nasty))
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data.startswith(b"%PDF"))
        self.assertEqual(self.get("/api/labs/3/pdf", user("Lab"), Fake(text="")).status_code, 200)


class Buttons(unittest.TestCase):
    """The Download PDF buttons are on the pages, and point at routes that exist."""
    def read(self, page):
        return (BASE / page).read_text(encoding="utf-8")

    def test_buttons_are_on_the_pages(self):
        self.assertIn("/pdf?download=1", self.read("lab.html"))
        self.assertIn("/api/labs/", self.read("lab.html"))
        self.assertIn("/api/prescriptions/", self.read("consultation.html"))
        self.assertIn("/pdf?download=1", self.read("consultation.html"))
        self.assertIn("/pdf?download=1", self.read("pharmacy-desk.html"))
        mine = self.read("my-records.html")
        self.assertIn("/api/labs/", mine)
        self.assertEqual(mine.count("/pdf?download=1"), 2)          # lab result + prescription

    def test_every_download_link_has_a_matching_server_route(self):
        rules = {r.rule for r in main.app.url_map.iter_rules()}
        for page in ("lab.html", "consultation.html", "pharmacy-desk.html", "my-records.html"):
            for kind in re.findall(r"/api/(labs|prescriptions)/' \+ encodeURIComponent\([^)]*\) \+ '/pdf\?download=1", self.read(page)):
                self.assertIn("/api/%s/<int:%s>/pdf" % (kind, "lab_id" if kind == "labs" else "rx_id"), rules, page)

    def test_lab_result_download_is_offered_only_for_finished_results(self):
        # lab.html: the link sits in the branch for stage 4 (result ready); my-records: only when "ready"
        lab = self.read("lab.html")
        self.assertLess(lab.index("} else {\n                    foot = flagChip(r)"), lab.index("/api/labs/' + encodeURIComponent"))
        self.assertIn("ready ? '<dl>'", self.read("my-records.html"))


if __name__ == "__main__":
    unittest.main()
