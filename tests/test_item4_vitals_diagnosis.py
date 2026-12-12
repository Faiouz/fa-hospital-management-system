"""Item 4 tests: vitals validation, ICD-10 lookup and visibility boundaries."""
import os
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

os.environ.setdefault("FA_DB_PASSWORD", "only-for-tests")
os.environ.setdefault("FA_SECRET_KEY", "x" * 40)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import main
import visit_routes

DOCTOR = {"user_id": 2, "first_name": "Amina", "last_name": "Lin", "role": "Doctor"}
RECEPTION = {"user_id": 3, "first_name": "R", "last_name": "Desk", "role": "Receptionist"}
ADMIN = {"user_id": 1, "first_name": "Admin", "last_name": "User", "role": "Admin"}


class VitalsValidation(unittest.TestCase):
    def test_empty_optional_vitals_are_allowed(self):
        values, code, errors = visit_routes._clinical_from({})
        self.assertEqual(errors, {})
        self.assertIsNone(code)
        self.assertTrue(all(v is None for v in values.values()))

    def test_valid_vitals_are_parsed(self):
        values, _, errors = visit_routes._clinical_from({"systolic": "140", "diastolic": "90", "weight": "62.5", "temperature": "38.0", "pulse": "80"})
        self.assertEqual(errors, {})
        self.assertEqual(values, {"systolic": 140, "diastolic": 90, "weight": 62.5, "temperature": 38.0, "pulse": 80})

    def test_every_range_is_checked(self):
        cases = [
            ({"systolic": "49", "diastolic": "40"}, "systolic"),
            ({"systolic": "261", "diastolic": "80"}, "systolic"),
            ({"systolic": "120", "diastolic": "29"}, "diastolic"),
            ({"systolic": "120", "diastolic": "161"}, "diastolic"),
            ({"weight": "0.4"}, "weight"),
            ({"weight": "400.1"}, "weight"),
            ({"temperature": "29.9"}, "temperature"),
            ({"temperature": "45.1"}, "temperature"),
            ({"pulse": "19"}, "pulse"),
            ({"pulse": "251"}, "pulse"),
        ]
        for body, field in cases:
            with self.subTest(body=body):
                _, _, errors = visit_routes._clinical_from(body)
                self.assertIn(field, errors)

    def test_one_sided_blood_pressure_is_refused(self):
        for body in ({"systolic": "120"}, {"diastolic": "80"}):
            _, _, errors = visit_routes._clinical_from(body)
            self.assertIn("systolic", errors)
            self.assertIn("diastolic", errors)

    def test_diastolic_must_be_lower_than_systolic(self):
        _, _, errors = visit_routes._clinical_from({"systolic": "80", "diastolic": "80"})
        self.assertIn("diastolic", errors)

    def test_fractional_pulse_non_numeric_and_nan_values_are_refused(self):
        _, _, errors = visit_routes._clinical_from({"pulse": "70.5", "weight": "heavy", "temperature": "NaN"})
        self.assertIn("pulse", errors)
        self.assertIn("weight", errors)
        self.assertIn("temperature", errors)


class DiagnosisCodeValidation(unittest.TestCase):
    def test_unknown_code_is_refused(self):
        class Cursor:
            def execute(self, sql, params):
                self.sql, self.params = sql, params
            def fetchone(self):
                return None
        with self.assertRaises(visit_routes.Refuse) as caught:
            visit_routes._valid_diagnosis_code(Cursor(), "NOPE")
        self.assertEqual(caught.exception.status, 400)
        self.assertIn("diagnosis_code", caught.exception.errors)

    def test_known_code_is_accepted(self):
        class Cursor:
            def execute(self, sql, params):
                self.params = params
            def fetchone(self):
                return {"code": "J20"}
        visit_routes._valid_diagnosis_code(Cursor(), "J20")

    def test_search_is_clinic_only_and_case_insensitive_collation_is_used(self):
        c = main.app.test_client()
        with mock.patch.object(visit_routes, "_me", return_value=RECEPTION):
            self.assertEqual(c.get("/api/diagnosis-codes?q=bronch").status_code, 403)
        calls = []
        def fake_query(sql, params=None):
            calls.append((sql, params))
            return [{"code": "J20", "title": "Acute bronchitis"}]
        with mock.patch.object(visit_routes, "_me", return_value=DOCTOR), mock.patch.object(visit_routes, "query", fake_query):
            response = c.get("/api/diagnosis-codes?q=BronCH")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["codes"][0]["code"], "J20")
        self.assertIn("COLLATE utf8mb4_unicode_ci", calls[0][0])
        self.assertEqual(calls[0][1], ("%BronCH%", "%BronCH%"))


class ClinicalVisibility(unittest.TestCase):
    def test_reception_gets_no_vitals_or_diagnosis_in_today_payload(self):
        dbrow = {
            "status": "In consultation", "appointment_code": "AP-1", "appointment_time": "09:00:00", "reason": "Cough",
            "patient_code": "PT-1", "full_name": "Patient One", "date_of_birth": date(1990, 1, 1), "doctor": "Dr. A",
            "allergies": "", "told": 0, "record_code": "CN-1", "diagnosis": "Bronchitis", "diagnosis_code": "J20",
            "notes": "private note", "treatment": "rest", "follow_up_date": None, "is_complete": 0,
            "diagnosis_title": "Acute bronchitis", "systolic": 140, "diastolic": 90, "weight_kg": 60,
            "temperature_c": 38.2, "pulse": 88, "secs": 10, "queue_ticket": 1,
        }
        captured = []
        def fake_query(sql, params=None):
            captured.append(sql)
            return [dbrow]
        with mock.patch.object(visit_routes, "query", fake_query):
            result = visit_routes._today_visits(RECEPTION)
        self.assertEqual(len(result), 1)
        self.assertNotIn("vital_sign", captured[0])
        self.assertNotIn("c.diagnosis_code", captured[0])
        self.assertNotIn("c.diagnosis,", captured[0])
        for forbidden in ("diagnosis", "dx", "notes", "treatment", "systolic", "diastolic", "weight", "temperature", "pulse", "draft"):
            self.assertNotIn(forbidden, result[0])

    def test_doctor_today_list_contains_vitals_only_for_the_doctors_own_queue(self):
        dbrow = {
            "status": "In consultation", "appointment_code": "AP-2", "appointment_time": "10:00:00", "reason": "Check-up",
            "patient_code": "PT-2", "full_name": "Patient Two", "date_of_birth": date(1990, 1, 1), "doctor": "Dr. Amina Lin",
            "allergies": "", "told": 0, "record_code": "CN-2", "diagnosis": "Hypertension", "diagnosis_code": "I10",
            "notes": "review", "treatment": "follow plan", "follow_up_date": None, "is_complete": 0,
            "diagnosis_title": "Essential (primary) hypertension", "systolic": 150, "diastolic": 95,
            "weight_kg": 70, "temperature_c": 37, "pulse": 82, "secs": 20, "queue_ticket": 2,
        }
        calls = []
        def fake_query(sql, params=None):
            calls.append((sql, params))
            return [dbrow]
        with mock.patch.object(visit_routes, "query", fake_query):
            result = visit_routes._today_visits(DOCTOR)
        self.assertEqual(result[0]["draft"]["systolic"], 150)
        self.assertEqual(result[0]["draft"]["diagnosis_code"], "I10")
        self.assertEqual(calls[0][1][1], DOCTOR["user_id"])
        self.assertIn("AND s.user_id = %s", calls[0][0])

    def test_doctor_cannot_read_another_doctors_patient_history_or_vitals(self):
        c = main.app.test_client()
        with mock.patch.object(visit_routes, "_me", return_value=DOCTOR), mock.patch.object(visit_routes, "is_my_patient", return_value=False), mock.patch.object(visit_routes, "query") as q:
            response = c.get("/api/visits/history/PT-OTHER")
        self.assertEqual(response.status_code, 403)
        q.assert_not_called()


if __name__ == "__main__":
    unittest.main()
