"""Leave for every kind of staff. The database is replaced by small fakes; no server is needed."""
import datetime as dt
import os
import re
import sys
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

from pymysql.err import ProgrammingError

os.environ.setdefault("FA_DB_PASSWORD", "only-for-tests")
os.environ.setdefault("FA_SECRET_KEY", "x" * 40)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import main                                                  # noqa: E402
import staff_routes as sr                                    # noqa: E402

BASE = Path(__file__).resolve().parent.parent
TOMORROW = dt.date.today() + dt.timedelta(days=1)
LATER = TOMORROW + dt.timedelta(days=3)


def me(role, uid=7):
    return {"user_id": uid, "first_name": "Test", "last_name": "User", "role": role}


class Cur:
    def __init__(self, job="Lab technician", owner=7, taken=False, booked=0, deleted=1, fail=None):
        self.calls, self.rowcount, self._row = [], deleted, None
        self.job, self.owner, self.taken, self.booked, self.fail = job, owner, taken, booked, fail

    def execute(self, sql, params=None):
        self.calls.append((sql, tuple(params or ())))
        if self.fail and "leave" in sql and not sql.startswith("SELECT s.staff_id"):
            raise self.fail
        if "FOR UPDATE" in sql:
            self._row = {"staff_id": 41, "staff_code": "X-1", "user_id": self.owner, "job_title": self.job, "first_name": "Hana", "last_name": "Lin"}
        elif "SELECT 1 FROM" in sql:
            self._row = {"x": 1} if self.taken else None
        elif "COUNT(*)" in sql:
            self._row = {"n": self.booked}
        else:
            self._row = None

    def fetchone(self):
        return self._row

    def find(self, text):
        return [c for c in self.calls if text in c[0]]


def tx_for(cur):
    @contextmanager
    def tx():
        yield cur
    return tx


class Routes(unittest.TestCase):
    def setUp(self):
        self.c = main.app.test_client()

    def call(self, method, role, cur, body=None, uid=7, url="/api/staff/X-1/leave"):
        answer = lambda me_, **kw: main.app.response_class(  # noqa: E731
            response=__import__("json").dumps(dict(ok=True, **kw)), mimetype="application/json")
        with mock.patch.object(sr, "_me", return_value=me(role, uid) if role else None), \
                mock.patch.object(sr, "_transaction", tx_for(cur)), mock.patch.object(sr, "_answer", answer), \
                mock.patch.object(sr, "_log") as log, mock.patch.object(sr, "notify_role") as notify:
            r = self.c.open(url, method=method, json=body)
        self.log, self.notify = log, notify
        return r

    def good(self):
        return {"from": TOMORROW.isoformat(), "to": LATER.isoformat(), "reason": "Family"}

    # ---- adding
    def test_every_kind_of_staff_can_add_their_own_leave(self):
        for role, job in (("Lab", "Lab technician"), ("Pharmacist", "Pharmacist"), ("Receptionist", "Receptionist"),
                          ("Billing", "Billing staff")):
            cur = Cur(job=job)
            r = self.call("POST", role, cur, self.good())
            self.assertEqual(r.status_code, 200, role)
            ins = cur.find("INSERT INTO staff_leave (staff_id,")
            self.assertEqual(len(ins), 1, role)
            self.assertEqual(ins[0][1], (41, TOMORROW, LATER, "Family", 7), role)
            self.assertFalse(cur.find("appointment"), role)                       # only doctors have visits to protect
            self.assertNotIn("doctor", r.get_json()["message"].lower(), role)
            self.log.assert_called_once()
            self.assertEqual(self.log.call_args[0][2], "LEAVE_ADD")

    def test_a_doctor_still_uses_doctor_leave_and_the_booking_check(self):
        cur = Cur(job="Doctor")
        r = self.call("POST", "Doctor", cur, self.good())
        self.assertEqual(r.status_code, 200)
        self.assertTrue(cur.find("INSERT INTO doctor_leave (doctor_id,"))
        self.assertTrue(cur.find("FROM appointment"))
        self.assertIn("doctor cannot be booked", r.get_json()["message"])
        cur = Cur(job="Doctor", booked=2)
        r = self.call("POST", "Doctor", cur, self.good())
        self.assertEqual(r.status_code, 409)
        self.assertIn("2 visit(s)", r.get_json()["error"])
        self.assertFalse(cur.find("INSERT"))

    def test_nobody_adds_leave_for_somebody_else_except_the_admin(self):
        for role, job in (("Lab", "Lab technician"), ("Receptionist", "Receptionist"), ("Doctor", "Doctor")):
            cur = Cur(job=job, owner=99)                                         # the row belongs to another account
            r = self.call("POST", role, cur, self.good())
            self.assertEqual(r.status_code, 404, role)
            self.assertFalse(cur.find("INSERT"), role)
        cur = Cur(job="Pharmacist", owner=99)
        self.assertEqual(self.call("POST", "Admin", cur, self.good()).status_code, 200)
        self.assertTrue(cur.find("INSERT INTO staff_leave"))

    def test_administrators_have_no_leave_at_all(self):
        for role in ("Admin", "Doctor"):
            for method, url in (("POST", "/api/staff/X-1/leave"), ("DELETE", "/api/staff/X-1/leave/5")):
                cur = Cur(job="Administrator", owner=7)
                r = self.call(method, role, cur, self.good() if method == "POST" else None, url=url)
                self.assertEqual(r.status_code, 400, (role, method))
                self.assertIn("Administrators do not have leave", r.get_json()["error"])
                self.assertFalse(cur.find("INSERT") or cur.find("DELETE"))
                self.notify.assert_not_called()

    def test_patients_visitors_and_guests_are_refused(self):
        for role, code in (("Patient", 403), ("Visitor", 403), (None, 401)):
            cur = Cur()
            self.assertEqual(self.call("POST", role, cur, self.good()).status_code, code, role)
            self.assertEqual(self.call("DELETE", role, cur, url="/api/staff/X-1/leave/5").status_code, code, role)
            self.assertEqual(cur.calls, [], role)

    def test_dates_and_reason_are_checked_before_the_database(self):
        yesterday = (dt.date.today() - dt.timedelta(days=1)).isoformat()
        bad = [({"from": yesterday, "to": yesterday}, "from"),
               ({"from": LATER.isoformat(), "to": TOMORROW.isoformat()}, "to"),
               ({"from": TOMORROW.isoformat(), "to": (TOMORROW + dt.timedelta(days=400)).isoformat()}, "to"),
               ({"from": TOMORROW.isoformat(), "to": LATER.isoformat(), "reason": "x" * 121}, "reason"),
               ({"from": "soon", "to": "later"}, "from"), ({}, "from")]
        for body, field in bad:
            cur = Cur()
            r = self.call("POST", "Lab", cur, body)
            self.assertEqual(r.status_code, 400, body)
            self.assertIn(field, r.get_json()["errors"], body)
            self.assertEqual(cur.calls, [], body)

    def test_overlap_is_refused(self):
        cur = Cur(taken=True)
        r = self.call("POST", "Lab", cur, self.good())
        self.assertEqual(r.status_code, 409)
        self.assertFalse(cur.find("INSERT"))

    # ---- the administrators are told
    def test_administrators_are_told_when_staff_add_or_cancel_leave(self):
        cur = Cur(job="Lab technician")
        self.call("POST", "Lab", cur, self.good())
        self.notify.assert_called_once()
        args = self.notify.call_args[0]
        self.assertEqual(args[1:3], ("Admin", "staff_leave"))
        self.assertIn("Hana Lin (Lab technician) will be away from %s to %s." % (TOMORROW, LATER), args[3])
        self.assertEqual(args[4], "staff.html")                      # a plain page name: the bell follows only those
        self.assertNotIn("Family", args[3])                                    # the reason stays out of the bell
        self.call("DELETE", "Lab", Cur(job="Lab technician"), url="/api/staff/X-1/leave/5")
        self.assertIn("cancelled a planned leave", self.notify.call_args[0][3])

    def test_no_bell_message_when_the_admin_does_it_or_when_it_fails(self):
        self.call("POST", "Admin", Cur(job="Pharmacist", owner=99), self.good())
        self.notify.assert_not_called()
        self.call("POST", "Lab", Cur(taken=True), self.good())                 # overlap: nothing was saved
        self.notify.assert_not_called()
        self.call("POST", "Lab", Cur(owner=99), self.good())                   # not their own record
        self.notify.assert_not_called()

    def test_doctors_leave_also_reaches_the_administrators(self):
        self.call("POST", "Doctor", Cur(job="Doctor"), self.good())
        self.assertIn("(Doctor) will be away", self.notify.call_args[0][3])

    # ---- removing
    def test_remove_uses_the_right_table(self):
        cur = Cur(job="Receptionist")
        self.assertEqual(self.call("DELETE", "Receptionist", cur, url="/api/staff/X-1/leave/5").status_code, 200)
        self.assertEqual(cur.find("DELETE FROM staff_leave")[0][1], (5, 41))
        cur = Cur(job="Doctor")
        self.call("DELETE", "Doctor", cur, url="/api/staff/X-1/leave/5")
        self.assertTrue(cur.find("DELETE FROM doctor_leave"))
        self.assertEqual(self.log.call_args[0][2], "LEAVE_REMOVE")

    def test_remove_of_missing_or_foreign_leave(self):
        self.assertEqual(self.call("DELETE", "Lab", Cur(deleted=0), url="/api/staff/X-1/leave/5").status_code, 404)
        cur = Cur(owner=99)
        self.assertEqual(self.call("DELETE", "Lab", cur, url="/api/staff/X-1/leave/5").status_code, 404)
        self.assertFalse(cur.find("DELETE"))

    # ---- the migration was not run
    def test_missing_table_gives_a_clear_message_not_a_crash(self):
        cur = Cur(fail=ProgrammingError(1146, "Table 'fa_hospital.staff_leave' doesn't exist"))
        r = self.call("POST", "Lab", cur, self.good())
        self.assertEqual(r.status_code, 503)
        self.assertIn("21_staff_leave_all.sql", r.get_json()["error"])
        r = self.call("DELETE", "Lab", Cur(fail=ProgrammingError(1146, "no table")), url="/api/staff/X-1/leave/5")
        self.assertEqual(r.status_code, 503)

    def test_other_database_errors_are_not_hidden(self):
        cur = Cur(fail=ProgrammingError(1064, "syntax"))
        r = self.call("POST", "Lab", cur, self.good())
        self.assertEqual(r.status_code, 500)


class Reading(unittest.TestCase):
    def test_leaves_merge_both_tables_and_survive_a_missing_staff_table(self):
        d = dt.date(2030, 1, 5)
        doc = [{"leave_id": 1, "sid": 10, "start_date": d, "end_date": d, "reason": None}]
        oth = [{"leave_id": 1, "sid": 41, "start_date": d, "end_date": d, "reason": "Rest"}]
        with mock.patch.object(sr, "query", side_effect=[doc, oth]):
            out = sr._leaves()
        self.assertEqual(set(out), {10, 41})
        self.assertEqual(out[41][0]["reason"], "Rest")
        with mock.patch.object(sr, "query", side_effect=[doc, ProgrammingError(1146, "gone")]):
            self.assertEqual(set(sr._leaves()), {10})
        with mock.patch.object(sr, "query", side_effect=[ProgrammingError(1146, "gone")]):
            with self.assertRaises(ProgrammingError):          # doctor_leave itself missing is a real error
                sr._leaves()
        with mock.patch.object(sr, "query", side_effect=[doc, ProgrammingError(1064, "syntax")]):
            with self.assertRaises(ProgrammingError):
                sr._leaves()

    def test_every_staff_account_gets_its_own_record_back(self):
        rows = [{"staff_id": 41, "staff_code": "LAB-001", "user_id": 7, "job_title": "Lab technician", "first_name": "Hana",
                 "last_name": "Lin", "active": 1, "email": "", "phone": "", "dept": "Laboratory", "specialty": None, "licence_no": None,
                 "counter": None, "section": "Blood tests", "room": None, "years_experience": None},
                {"staff_id": 10, "staff_code": "DOC-001", "user_id": 3, "job_title": "Doctor", "first_name": "Amara",
                 "last_name": "Osei", "active": 1, "email": "", "phone": "", "dept": "Medicine", "specialty": "GP", "licence_no": None,
                 "counter": None, "section": None, "room": "R1", "years_experience": 5}]
        leaves = {41: [{"id": 2, "from": "2030-01-05", "to": "2030-01-06", "reason": "Rest"}]}
        with main.app.test_request_context(), mock.patch.object(sr, "_rows", return_value=rows), \
                mock.patch.object(sr, "_leaves", return_value=leaves), mock.patch.object(sr, "_schedules", return_value={}), \
                mock.patch.object(sr, "_history", return_value={}), mock.patch.object(sr, "query", return_value=[{"name": "Laboratory"}]):
            lab = sr._answer(me("Lab", 7)).get_json()
            self.assertEqual(lab["mine"]["id"], "LAB-001")
            self.assertEqual(lab["mine"]["leave"][0]["reason"], "Rest")
            self.assertEqual([m["id"] for m in lab["staff"]], ["DOC-001"])      # others still see only the doctors
            self.assertNotIn("reason", str(lab["staff"]))                       # and never a reason
            admin = sr._answer(me("Admin", 7)).get_json()
            self.assertNotIn("mine", admin)                                     # administrators have no leave, so no record of their own
            self.assertEqual(len(admin["staff"]), 2)                            # but they see everybody, with the leave of each
            patient = sr._answer(me("Patient", 99)).get_json()
            self.assertNotIn("mine", patient)


class Files(unittest.TestCase):
    def read(self, name):
        return (BASE / name).read_text(encoding="utf8")

    def test_migration_is_safe_to_run_twice_and_leaves_doctors_alone(self):
        sql = self.read("database/21_staff_leave_all.sql")
        self.assertIn("CREATE TABLE IF NOT EXISTS staff_leave", sql)
        self.assertIn("REFERENCES staff (staff_id) ON DELETE CASCADE", sql)
        self.assertIn("CHECK (end_date >= start_date)", sql)
        self.assertNotRegex(sql, r"(?i)\b(DROP|ALTER|DELETE FROM|TRUNCATE)\b")

    def test_my_leave_page_opens_for_every_desk_that_links_to_it(self):
        roles = re.search(r'data-roles="([^"]*)"', self.read("my-leave.html")).group(1).split()
        for desk, role in (("lab-desk.html", "Lab"), ("pharmacy-desk.html", "Pharmacist"), ("billing-desk.html", "Billing"),
                           ("reception.html", "Receptionist")):
            self.assertIn('href="my-leave.html"', self.read(desk), desk)
            self.assertIn(role, roles, desk)
        self.assertNotIn("my-leave.html", self.read("admin.html"))              # administrators have no leave
        self.assertNotIn("Admin", roles)
        self.assertNotIn("Patient", roles)
        self.assertNotIn("Visitor", roles)

    def test_staff_editor_shows_leave_for_everyone(self):
        html = self.read("staff-edit.html")
        self.assertIn("$('leaveCard').hidden = rec.role === 'Administrator';", html)   # everyone but administrators
        self.assertNotIn("$('leaveCard').hidden = !doctor", html)


if __name__ == "__main__":
    unittest.main()
