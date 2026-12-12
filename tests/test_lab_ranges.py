"""Checks for lab reference ranges and automatic flagging. No database is needed: it is replaced by small fakes."""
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

import main                                                  # noqa: E402,F401
import lab_routes as lr                                      # noqa: E402

BASE = Path(__file__).resolve().parent.parent
D = Decimal
HB_FEMALE = {"unit": "g/dL", "low_value": D("12.00"), "high_value": D("15.50"),
             "critical_low": D("7.00"), "critical_high": D("20.00"), "sex": "Female"}


def user(role="Lab"):
    return {"user_id": 7, "first_name": "Test", "last_name": "User", "role": role}


class Cur:
    """Gives fetchone() the answer of the first key found in the statement; remembers every statement."""
    def __init__(self, answers):
        self.answers, self.calls, self._row = answers, [], None

    def execute(self, sql, params=None):
        self.calls.append((sql, tuple(params or ())))
        self._row = next((v for k, v in self.answers.items() if k in sql), None)

    def fetchone(self):
        return self._row

    def fetchall(self):
        return []

    def find(self, text):
        return [c for c in self.calls if text in c[0]]


def tx_for(cur):
    @contextmanager
    def tx():
        yield cur
    return tx


def answers(status="In analysis", ready=True, rng=HB_FEMALE, dob=dt.date(1990, 1, 1), gender="Female"):
    a = {"FROM lab_request r JOIN lab_test t": {"lab_request_id": 3, "status": status, "patient_code": "PT-1", "test": "Haemoglobin"}}
    if ready:
        a["information_schema.columns"] = {"a": 1, "b": 1}
    a["AS dob"] = {"tid": 1, "dob": dob, "gender": gender}
    if rng:
        a["FROM lab_reference_range"] = rng
    a["AS doctor_user"] = {"doctor_user": 31, "full_name": "Amara Osei"}
    return a


class Pure(unittest.TestCase):
    def test_flags_at_and_around_the_limits(self):
        r = HB_FEMALE
        self.assertEqual(lr.flag_for(D("12.00"), r), "Normal")          # a limit itself is normal
        self.assertEqual(lr.flag_for(D("15.50"), r), "Normal")
        self.assertEqual(lr.flag_for(D("11.99"), r), "Low")
        self.assertEqual(lr.flag_for(D("15.51"), r), "High")
        self.assertEqual(lr.flag_for(D("7.00"), r), "Low")              # exactly the critical limit is not yet critical
        self.assertEqual(lr.flag_for(D("6.99"), r), "Critical low")
        self.assertEqual(lr.flag_for(D("20.01"), r), "Critical high")

    def test_a_missing_limit_is_not_used(self):
        chol = {"low_value": None, "high_value": D("200"), "critical_low": None, "critical_high": None}
        self.assertEqual(lr.flag_for(D("0"), chol), "Normal")           # no lower limit
        self.assertEqual(lr.flag_for(D("201"), chol), "High")

    def test_age_counts_birthdays(self):
        self.assertEqual(lr._age(dt.date(2000, 6, 15), dt.date(2026, 6, 14)), 25)
        self.assertEqual(lr._age(dt.date(2000, 6, 15), dt.date(2026, 6, 15)), 26)

    def test_other_or_empty_gender_can_only_match_an_any_range(self):
        self.assertEqual(lr._sex("Female"), "Female")
        self.assertEqual(lr._sex("Other"), "Any")
        self.assertEqual(lr._sex(None), "Any")

    def test_no_birth_date_means_no_range(self):
        self.assertIsNone(lr._find_range(lambda *a: self.fail("must not ask the database"), 1, "Male", None))

    def test_texts(self):
        self.assertEqual(lr._fmt(D("9.80")), "9.8")
        self.assertEqual(lr._fmt(D("100.00")), "100")
        self.assertEqual(lr.range_text(D("12"), D("15.5")), "12-15.5")
        self.assertEqual(lr.range_text(None, D("200")), "up to 200")
        self.assertEqual(lr.range_text(D("4"), None), "at least 4")


class Route(unittest.TestCase):
    def setUp(self):
        lr._READY = False
        self.c = main.app.test_client()

    def tearDown(self):
        lr._READY = False

    def post(self, cur, body, role="Lab"):
        with mock.patch.object(lr, "_me", return_value=user(role)), \
                mock.patch.object(lr, "_transaction", tx_for(cur)), \
                mock.patch.object(lr, "_labs", return_value=[]), mock.patch.object(lr, "_tests", return_value=[]), \
                mock.patch.object(lr, "_log") as log, \
                mock.patch.object(lr, "notify_user") as notify:
            r = self.c.post("/api/labs/3/result", json=body)
        self.log, self.notify = log, notify
        return r

    def update(self, cur):
        return cur.find("UPDATE lab_request SET status = 'Result ready'")[0]

    def test_a_low_value_is_flagged_by_the_server(self):
        cur = Cur(answers())
        r = self.post(cur, {"value": "9.8", "result": "", "abnormal": False})      # the browser says "not abnormal": ignored
        self.assertEqual(r.status_code, 200)
        sql, p = self.update(cur)
        self.assertIn("result_flag", sql)
        self.assertEqual(p[1], 1)                                                  # is_abnormal
        self.assertEqual(p[-1], 3)
        self.assertEqual(p[-2], "Low")
        self.assertEqual((p[2], p[3], p[4], p[5]), (D("9.8"), "g/dL", D("12.00"), D("15.50")))   # the range used is copied
        self.assertIn("Haemoglobin 9.8 g/dL (reference 12-15.5): Low", p[0])

    def test_a_normal_value_ignores_a_false_abnormal_tick(self):
        cur = Cur(answers())
        r = self.post(cur, {"value": "13", "abnormal": True})
        self.assertEqual(r.status_code, 200)
        p = self.update(cur)[1]
        self.assertEqual(p[1], 0)
        self.assertEqual(p[-2], "Normal")

    def test_critical_value_and_comma_decimal(self):
        cur = Cur(answers())
        self.assertEqual(self.post(cur, {"value": "6,5"}).status_code, 200)
        self.assertEqual(self.update(cur)[1][-2], "Critical low")

    def test_a_note_is_kept_after_the_computed_line(self):
        cur = Cur(answers())
        self.post(cur, {"value": "13", "result": "Haemolysed sample"})
        text = self.update(cur)[1][0]
        self.assertTrue(text.endswith("\nHaemolysed sample"))
        self.assertNotIn("\\n", text)                                              # a real line break, not a backslash

    def test_value_is_required_when_a_range_exists(self):
        cur = Cur(answers())
        r = self.post(cur, {"result": "looks fine"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("value", r.get_json()["errors"])
        self.assertFalse(cur.find("UPDATE lab_request SET status = 'Result ready'"))

    def test_bad_numbers_are_refused_before_the_database(self):
        for bad in ("abc", "1e5", "NaN", "Infinity", "9.999", "99999999", "-5", "1 2", True, [1]):
            cur = Cur(answers())
            r = self.post(cur, {"value": bad, "result": "x y"})
            self.assertEqual(r.status_code, 400, bad)
            self.assertIn("value", r.get_json()["errors"], bad)
            self.assertEqual(cur.calls, [], bad)

    def test_nothing_at_all_is_refused(self):
        r = self.post(Cur(answers()), {})
        self.assertEqual(r.status_code, 400)
        self.assertIn("result", r.get_json()["errors"])

    def test_test_without_a_range_works_the_old_way(self):
        cur = Cur(answers(rng=None))
        r = self.post(cur, {"result": "Blood group A positive", "abnormal": True})
        self.assertEqual(r.status_code, 200)
        sql, p = self.update(cur)
        self.assertNotIn("result_flag", sql)
        self.assertEqual(p, ("Blood group A positive", 1, 3))

    def test_old_way_still_needs_text(self):
        r = self.post(Cur(answers(rng=None)), {"value": "5"})
        self.assertEqual(r.status_code, 400)

    def test_without_the_migration_everything_is_the_old_way(self):
        cur = Cur(answers(ready=False))
        r = self.post(cur, {"result": "Hb 9.1", "abnormal": True})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(cur.find("FROM lab_reference_range"))
        self.assertEqual(self.update(cur)[1], ("Hb 9.1", 1, 3))

    def test_wrong_status_is_refused_and_nothing_is_written(self):
        cur = Cur(answers(status="Sample collected"))
        r = self.post(cur, {"value": "9.8"})
        self.assertEqual(r.status_code, 409)
        self.assertFalse(cur.find("UPDATE lab_request SET status = 'Result ready'"))

    def test_only_the_lab_may_save_results(self):
        for role in ("Doctor", "Admin", "Patient"):
            self.assertEqual(self.post(Cur(answers()), {"value": "9.8"}, role=role).status_code, 403, role)

    def test_audit_and_bell_hold_the_flag_but_never_the_number(self):
        cur = Cur(answers())
        self.post(cur, {"value": "9.87", "result": "note-secret"})
        detail = self.log.call_args[0][-1]
        self.assertIn("Low", detail)
        self.assertNotIn("9.8", detail)
        self.assertNotIn("note-secret", detail)
        msg = self.notify.call_args[0][3]
        self.assertIn("Low", msg)
        self.assertNotIn("9.8", msg)
        self.assertNotIn("note-secret", msg)

    def test_range_query_prefers_the_sex_specific_range(self):
        self.assertIn("ORDER BY (sex = 'Any')", lr.RANGE_SQL)
        self.assertIn("BETWEEN age_min_years AND age_max_years", lr.RANGE_SQL)


class Files(unittest.TestCase):
    def read(self, name):
        return (BASE / name).read_text(encoding="utf8")

    def test_migration_is_safe_to_run_twice(self):
        sql = self.read("database/20_lab_reference_ranges.sql")
        self.assertIn("CREATE TABLE IF NOT EXISTS lab_reference_range", sql)
        self.assertEqual(sql.count("ADD COLUMN IF NOT EXISTS"), 5)
        self.assertIn("INSERT IGNORE INTO lab_test", sql)
        self.assertIn("WHERE NOT EXISTS (SELECT 1 FROM lab_reference_range)", sql)
        self.assertIn("MODIFY result_text VARCHAR(2000)", sql)

    def test_both_lab_pages_have_the_number_box_and_the_flag_chip(self):
        for page in ("lab.html", "lab-desk.html"):
            html = self.read(page)
            self.assertIn('id="rVal"', html, page)
            self.assertIn("function flagChip(r)", html, page)
            self.assertIn("value: draft.val", html.replace("value: draft.val.trim()", "value: draft.val"), page)
            # one value sent, the flag is never sent by the browser
            self.assertNotIn("flag:", html.split("function readDraft")[1].split("function saved")[0], page)

    def test_the_ids_the_pages_use_for_the_range_exist_in_the_api(self):
        src = self.read("lab_routes.py")
        for key in ('"range"', '"flag"', '"value"', '"unit"', '"low"', '"high"'):
            self.assertIn(key, src)


if __name__ == "__main__":
    unittest.main()
