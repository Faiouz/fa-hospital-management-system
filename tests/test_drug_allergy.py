"""Checks for the drug allergy warning on prescriptions. No database is needed: the database is replaced by a small fake."""
import datetime as dt
import os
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
import pharmacy_routes as pr                                 # noqa: E402

BASE = Path(__file__).resolve().parent.parent
AMOX = {"medication_id": 1, "name": "Amoxicillin", "strength": "500 mg", "expiry_date": None}
PARA = {"medication_id": 2, "name": "Paracetamol", "strength": "500 mg", "expiry_date": None}
ALIASES = [{"medication_name": "Amoxicillin", "allergen": "penicillin"}, {"medication_name": "Paracetamol", "allergen": "acetaminophen"}]


def doctor():
    return {"user_id": 7, "first_name": "Test", "last_name": "Doctor", "role": "Doctor"}


class Cur:
    """Gives the rows a prescription needs. alias_error: what the rule table does (a missing table, another failure)."""
    def __init__(self, allergies, meds, aliases=ALIASES, alias_error=None):
        self.allergies, self.meds, self.aliases, self.alias_error = allergies, meds, aliases, alias_error
        self.calls, self.lastrowid, self._res = [], 55, None

    def execute(self, sql, params=None):
        self.calls.append((sql, tuple(params or ())))
        if "FROM medication_allergen" in sql and self.alias_error:
            raise self.alias_error
        today = dt.date.today()
        table = [("FROM staff s JOIN doctor x", {"staff_id": 2}),
                 ("FROM appointment a JOIN patient p", {"appointment_id": 8, "appointment_date": today, "status": "In consultation",
                                                        "doctor_id": 2, "patient_id": 4, "patient_code": "PT-9", "full_name": "Amara Osei"}),
                 ("MAX(consultation_id)", {"c": 6}),
                 ("FROM medication WHERE medication_id IN", self.meds),
                 ("FROM medication_allergen", self.aliases),
                 ("FROM allergy WHERE patient_id", [{"substance": a} for a in self.allergies])]
        self._res = next((v for k, v in table if k in sql), None)

    def executemany(self, sql, rows):
        self.calls.append((sql, tuple(rows)))

    def fetchone(self):
        return self._res

    def fetchall(self):
        return self._res if isinstance(self._res, list) else []

    def like(self, text):
        return [c for c in self.calls if text in c[0]]


def tx(cur):
    @contextmanager
    def t():
        yield cur
    return t


def body(med_id=1, **extra):
    b = {"visit": "AP-1", "items": [{"medId": med_id, "dosage": "1 tablet, 3 times a day", "qty": 15, "days": 5}]}
    b.update(extra)
    return b


class Rule(unittest.TestCase):
    """find_clashes(): the keyword rule on its own."""
    A = {"amoxicillin": {"penicillin", "amoxicillin"}, "ibuprofen": {"nsaid", "aspirin"}}

    def test_a_penicillin_allergy_clashes_with_amoxicillin(self):
        r = pr.find_clashes(["Penicillin"], [("Amoxicillin", "500 mg")], self.A)
        self.assertEqual(r, [{"medicine": "Amoxicillin 500 mg", "allergy": "Penicillin"}])

    def test_other_medicines_do_not_clash(self):
        self.assertEqual(pr.find_clashes(["penicillin"], [("Paracetamol", "500 mg")], self.A), [])

    def test_the_medicines_own_name_is_enough_without_the_rule_table(self):
        self.assertEqual(len(pr.find_clashes(["Ibuprofen"], [("Ibuprofen", "200 mg")], {})), 1)
        self.assertEqual(pr.find_clashes(["penicillin"], [("Amoxicillin", "500 mg")], {}), [])      # needs the table

    def test_words_inside_a_longer_allergy_text_and_capitals(self):
        self.assertEqual(len(pr.find_clashes(["Severe NSAIDs allergy"], [("Ibuprofen", "200 mg")], self.A)), 1)

    def test_very_short_allergy_text_never_matches(self):
        self.assertEqual(pr.find_clashes(["a", "no"], [("Amoxicillin", "500 mg")], self.A), [])

    def test_one_warning_per_medicine(self):
        r = pr.find_clashes(["penicillin", "amoxicillin"], [("Amoxicillin", "500 mg")], self.A)
        self.assertEqual(len(r), 1)


class Prescribing(unittest.TestCase):
    def setUp(self):
        self.c = main.app.test_client()

    def post(self, cur, payload, me=None):
        with mock.patch.object(pr, "_me", return_value=me or doctor()), mock.patch.object(pr, "_transaction", tx(cur)), \
                mock.patch.object(pr, "_meds", return_value=[]), mock.patch.object(pr, "_rx", return_value=[]):
            return self.c.post("/api/prescriptions", json=payload)

    def test_a_clash_is_refused_once_with_the_warning(self):
        cur = Cur(["penicillin"], [AMOX])
        r = self.post(cur, body())
        j = r.get_json()
        self.assertEqual(r.status_code, 409)
        self.assertFalse(j["ok"])
        self.assertEqual(j["allergy"], [{"medicine": "Amoxicillin 500 mg", "allergy": "penicillin"}])
        self.assertIn("items", j["errors"])                        # so the page shows it next to the form, not as a pop-up

    def test_a_refused_prescription_saves_nothing_and_notifies_nobody(self):
        cur = Cur(["penicillin"], [AMOX])
        self.post(cur, body())
        self.assertEqual(cur.like("INSERT INTO prescription ("), [])
        self.assertEqual(cur.like("INSERT INTO prescription_item"), [])
        self.assertEqual(cur.like("INSERT INTO notification"), [])
        self.assertEqual(cur.like("INSERT INTO audit_log"), [])

    def test_with_a_reason_it_is_saved_and_the_override_is_in_the_audit_log(self):
        cur = Cur(["penicillin"], [AMOX])
        r = self.post(cur, body(override={"reason": "Allergy tested negative last year"}))
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(len(cur.like("INSERT INTO prescription (")), 1)
        logs = [c for c in cur.like("INSERT INTO audit_log")]
        actions = [c[1][1] for c in logs]
        self.assertIn("RX_CREATE", actions)
        override = [c for c in logs if c[1][1] == "RX_ALLERGY_OVERRIDE"]
        self.assertEqual(len(override), 1)
        self.assertEqual(override[0][1][0], 7)                    # who did it
        self.assertIn("Allergy tested negative last year", override[0][1][4])
        self.assertIn("Amoxicillin", override[0][1][4])
        self.assertLessEqual(len(override[0][1][4]), 255)         # fits the audit_log column

    def test_the_pharmacists_are_told_it_was_overridden_but_not_why_or_what(self):
        cur = Cur(["penicillin"], [AMOX])
        self.post(cur, body(override={"reason": "Allergy tested negative last year"}))
        ins = cur.like("INSERT INTO notification")
        self.assertEqual(len(ins), 1)
        text = " ".join(map(str, ins[0][1]))
        self.assertIn("allergy warning overridden", text)
        self.assertNotIn("penicillin", text.lower())
        self.assertNotIn("tested negative", text)
        self.assertNotIn("1 tablet", text)
        self.assertLessEqual(len(ins[0][1][1]), 200)

    def test_a_too_short_or_missing_reason_is_refused_and_nothing_is_saved(self):
        for ov in ({"reason": "ok"}, {"reason": "     "}, {}, {"reason": "x" * 201}, "yes"):
            cur = Cur(["penicillin"], [AMOX])
            r = self.post(cur, body(override=ov))
            self.assertEqual(r.status_code, 400, ov)
            self.assertEqual(cur.like("INSERT INTO prescription ("), [], ov)
            self.assertEqual(cur.like("INSERT INTO notification"), [], ov)

    def test_no_clash_means_no_warning_and_the_notification_is_unchanged(self):
        cur = Cur(["penicillin"], [PARA])
        r = self.post(cur, body(med_id=2))
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual([c for c in cur.like("INSERT INTO audit_log") if c[1][1] == "RX_ALLERGY_OVERRIDE"], [])
        self.assertNotIn("overridden", " ".join(map(str, cur.like("INSERT INTO notification")[0][1])))

    def test_a_reason_sent_when_there_is_no_clash_is_not_logged_as_an_override(self):
        cur = Cur([], [AMOX])
        r = self.post(cur, body(override={"reason": "just in case"}))
        self.assertEqual(r.status_code, 200)
        self.assertEqual([c for c in cur.like("INSERT INTO audit_log") if c[1][1] == "RX_ALLERGY_OVERRIDE"], [])

    def test_a_patient_with_no_allergies_is_never_warned(self):
        self.assertEqual(self.post(Cur([], [AMOX]), body()).status_code, 200)

    def test_the_check_reads_only_this_patients_allergies(self):
        cur = Cur(["penicillin"], [AMOX])
        self.post(cur, body())
        q = cur.like("FROM allergy WHERE patient_id")
        self.assertEqual(q[0][1], (4,))                            # patient_id of the visit, never taken from the request

    def test_only_doctors_may_prescribe(self):
        for role in ("Admin", "Pharmacist", "Lab", "Patient", "Reception"):
            cur = Cur(["penicillin"], [AMOX])
            r = self.post(cur, body(override={"reason": "I know best"}), me={"user_id": 1, "first_name": "A", "last_name": "B", "role": role})
            self.assertEqual(r.status_code, 403, role)
            self.assertEqual(cur.calls, [], role)

    def test_missing_rule_table_still_warns_for_the_medicines_own_name(self):
        missing = pymysql.err.ProgrammingError(1146, "Table 'fa_hospital.medication_allergen' doesn't exist")
        cur = Cur(["amoxicillin"], [AMOX], alias_error=missing)
        self.assertEqual(self.post(cur, body()).status_code, 409)
        cur = Cur(["penicillin"], [AMOX], alias_error=missing)      # without the table this link is unknown, but nothing crashes
        self.assertEqual(self.post(cur, body()).status_code, 200)

    def test_other_database_errors_are_not_hidden(self):
        deadlock = pymysql.err.OperationalError(1213, "Deadlock found when trying to get lock")
        cur = Cur(["penicillin"], [AMOX], alias_error=deadlock)
        with self.assertRaises(pymysql.err.OperationalError):
            pr._allergy_clashes(cur, 4, {1: AMOX})


class Pages(unittest.TestCase):
    def test_the_consultation_page_has_the_warning_and_builds_it_safely(self):
        html = (BASE / "consultation.html").read_text(encoding="utf-8")
        for needle in ('id="rxWarn"', 'id="rxReason"', 'id="rxOverride"', 'id="rxWarnBack"', 'role="alert"'):
            self.assertIn(needle, html)
        self.assertIn("li.textContent = c.medicine", html)          # the server's text never goes through innerHTML
        warn = html[html.index('id="rxWarn"'):html.index('id="rxWarnBack"')]
        self.assertNotIn("#fff", warn.lower())                      # colours come from the theme variables
        self.assertIn("var(--surface)", warn)

    def test_the_request_helper_sends_the_override_only_when_given(self):
        js = (BASE / "static" / "flow.js").read_text(encoding="utf-8")
        self.assertIn("function (visit, items, override)", js)
        self.assertIn("if (override) body.override = override", js)

    def test_the_sql_file_is_new_numbered_and_starts_with_use(self):
        sql = (BASE / "database" / "19_drug_allergy.sql").read_text(encoding="utf-8")
        code = [l for l in sql.splitlines() if l.strip() and not l.startswith("--")]
        self.assertEqual(code[0], "USE fa_hospital;")
        self.assertIn("medication_allergen", sql)
        self.assertIn("'Amoxicillin', 'penicillin'", sql)


if __name__ == "__main__":
    unittest.main()
