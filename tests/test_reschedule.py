"""Checks for moving a booked visit (PUT /api/bookings/<code>) and that booking a new visit still follows the same rules.
No database is needed: query() and get_connection() are replaced by small fakes that remember what was asked."""
import datetime as dt
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

import pymysql

os.environ.setdefault("FA_DB_PASSWORD", "only-for-tests")
os.environ.setdefault("FA_SECRET_KEY", "x" * 40)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import booking_routes                                        # noqa: E402
import main                                                  # noqa: E402


def next_monday():
    d = dt.date.today() + dt.timedelta(days=3)
    while d.isoweekday() != 1:
        d += dt.timedelta(days=1)
    return d


MON = next_monday()
SUN = MON + dt.timedelta(days=6)
RECEPTION = {"user_id": 3, "first_name": "Rita", "last_name": "Reception", "role": "Receptionist"}
ADMIN = {"user_id": 1, "first_name": "Ada", "last_name": "Admin", "role": "Admin"}
PATIENT = {"user_id": 20, "first_name": "Amara", "last_name": "Osei", "role": "Patient"}


class FakeCursor:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        self.conn.statements.append((sql, params))
        if sql.startswith("UPDATE appointment SET doctor_id"):
            if self.conn.fail_slot:
                raise pymysql.err.IntegrityError(1062, "Duplicate entry for key 'uq_appointment_slot'")
            return self.conn.changed
        if sql.startswith("INSERT INTO appointment") and self.conn.fail_slot:
            raise pymysql.err.IntegrityError(1062, "Duplicate entry for key 'uq_appointment_slot'")
        return 1

    def fetchone(self):
        return {"n": 1013}


class FakeConn:
    def __init__(self, changed=1, fail_slot=False):
        self.statements, self.changed, self.fail_slot = [], changed, fail_slot
        self.committed = self.rolled_back = False

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        pass


class Base(unittest.TestCase):
    def setUp(self):
        self.c = main.app.test_client()
        self.visit = {"appointment_id": 5, "status": "Booked", "doctor_id": 1, "d": MON, "t": dt.timedelta(hours=9, minutes=30),
                      "patient_id": 7, "patient_code": "PT-2026-0001", "full_name": "Amara Osei", "patient_user": 20,
                      "doctor": "Dr. Karim Haddad"}
        self.shifts = [{"start_time": dt.timedelta(hours=9), "end_time": dt.timedelta(hours=12)}]
        self.doctor_found, self.leave, self.double = True, False, False
        self.visit_found = True
        self.queries, self.conn = [], FakeConn()

    # the fake database
    def query(self, sql, params=None):
        self.queries.append((sql, list(params or [])))
        if "WHERE a.appointment_code" in sql:
            return [self.visit] if self.visit_found else []
        if "FROM doctor d JOIN staff s" in sql:
            return [{"staff_id": 2, "name": params[0]}] if self.doctor_found else []
        if "FROM doctor_schedule" in sql:
            return self.shifts
        if "SELECT 1 FROM appointment WHERE patient_id" in sql:
            return [{"1": 1}] if self.double else []
        if "FROM patient WHERE patient_code" in sql:
            return [{"patient_id": 7, "patient_code": "PT-2026-0001", "full_name": "Amara Osei", "status": "Active"}]
        return []

    def call(self, method, url, body=None, me=ADMIN):
        with mock.patch.object(booking_routes, "_me", return_value=me), mock.patch.object(booking_routes, "query", self.query), \
                mock.patch.object(booking_routes, "get_connection", lambda: self.conn), \
                mock.patch.object(booking_routes, "on_leave", lambda staff_id, day: self.leave):
            return getattr(self.c, method)(url, json=body)

    def move(self, doctor="Dr. Amina Lin", day=MON, time="10:00", **kw):
        return self.call("put", "/api/bookings/AP-1005", {"doctor": doctor, "date": day.isoformat(), "time": time}, **kw)

    def updated(self):
        return [s for s in self.conn.statements if s[0].startswith("UPDATE appointment SET doctor_id")]


class WhoMayMove(Base):
    def test_not_logged_in(self):
        self.assertEqual(self.move(me=None).status_code, 401)

    def test_roles_that_must_not_move_a_visit(self):
        for role in ("Receptionist", "Doctor", "Lab", "Pharmacist", "Billing", "Visitor"):   # the Admin moves a visit for a patient, not the Receptionist
            self.assertEqual(self.move(me={"user_id": 9, "first_name": "x", "last_name": "y", "role": role}).status_code, 403, role)
        self.assertEqual(self.queries, [])                   # a refused person never reaches the database

    def test_missing_visit_and_someone_elses_visit_get_the_same_answer(self):
        self.visit_found = False
        missing = self.move()
        self.visit_found, self.visit["patient_user"] = True, 99          # the visit belongs to another patient
        other = self.move(me=PATIENT)
        self.assertEqual((missing.status_code, other.status_code), (404, 404))
        self.assertEqual(missing.get_json(), other.get_json())
        self.assertEqual(self.updated(), [])

    def test_a_patient_may_move_their_own_visit(self):
        self.assertEqual(self.move(me=PATIENT).status_code, 200)

    def test_a_visit_whose_patient_has_no_login_account_belongs_to_no_patient_user(self):
        self.visit["patient_user"] = None                    # NULL in the database: the patient has no account linked
        self.assertEqual(self.move(me=PATIENT).status_code, 404)
        self.assertEqual(self.call("delete", "/api/bookings/AP-1005", me=PATIENT).status_code, 404)
        self.assertEqual(self.updated(), [])
        self.assertEqual(self.move(me=ADMIN).status_code, 200)           # the Admin is not affected


class Moving(Base):
    def test_valid_move_changes_the_visit_keeps_its_number_and_writes_the_audit_log(self):
        r = self.move()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["booking"], {"id": "AP-1005", "patient": "Amara Osei", "patientId": "PT-2026-0001",
                                                   "doctor": "Dr. Amina Lin", "date": MON.isoformat(), "time": "10:00"})
        sql, args = self.updated()[0]
        self.assertEqual(args, (2, MON, "10:00:00", 5))
        self.assertIn("status = 'Booked'", sql)
        log = [s for s in self.conn.statements if s[0].startswith("INSERT INTO audit_log")][0]
        self.assertEqual(log[1][1], "BOOKING_RESCHEDULE")
        self.assertIn("09:30 -> Dr. Amina Lin", log[1][3])
        self.assertTrue(self.conn.committed)

    def test_a_visit_that_has_started_or_finished_cannot_be_moved(self):
        for status in ("Waiting", "In consultation", "Completed", "Cancelled", "No show"):
            self.visit["status"] = status
            self.assertEqual(self.move().status_code, 409, status)
        self.assertEqual(self.updated(), [])

    def test_moving_to_the_same_time_is_refused(self):
        self.visit["doctor_id"] = 2
        r = self.move(time="09:30")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.updated(), [])

    def test_a_time_taken_by_someone_else_is_refused_by_the_database_key(self):
        self.conn.fail_slot = True
        r = self.move()
        self.assertEqual(r.status_code, 409)
        self.assertTrue(self.conn.rolled_back)
        self.assertFalse(self.conn.committed)

    def test_visit_checked_in_during_the_request_is_not_changed(self):
        self.conn.changed = 0                                # the UPDATE found no 'Booked' row any more
        r = self.move()
        self.assertEqual(r.status_code, 409)
        self.assertTrue(self.conn.rolled_back)

    def test_the_moved_visit_does_not_count_as_a_second_visit_of_the_patient(self):
        self.move()
        sql, args = [q for q in self.queries if "SELECT 1 FROM appointment WHERE patient_id" in q[0]][0]
        self.assertIn("appointment_id <> %s", sql)
        self.assertEqual(args[-1], 5)

    def test_patient_already_has_another_visit_at_that_time(self):
        self.double = True
        r = self.move()
        self.assertEqual(r.status_code, 409)
        self.assertIn("already has a visit", r.get_json()["error"])
        self.assertEqual(self.updated(), [])


class ReceptionAndTheFiveMonthLimit(Base):
    def test_receptionist_cannot_move_but_can_still_cancel(self):
        self.assertEqual(self.move(me=RECEPTION).status_code, 403)
        self.assertEqual(self.updated(), [])
        self.assertEqual(self.call("delete", "/api/bookings/AP-1005", me=RECEPTION).status_code, 200)

    def test_last_bookable_day_is_five_months_ahead(self):
        f = booking_routes.last_bookable_day
        self.assertEqual(f(dt.date(2026, 12, 2)), dt.date(2027, 5, 2))
        self.assertEqual(f(dt.date(2026, 8, 31)), dt.date(2027, 1, 31))
        self.assertEqual(f(dt.date(2026, 9, 30)), dt.date(2027, 2, 28))      # February is shorter
        self.assertEqual(f(dt.date(2027, 10, 31)), dt.date(2028, 3, 31))
        self.assertEqual(f(dt.date(2027, 9, 30)), dt.date(2028, 2, 29))      # leap year

    def test_the_last_day_is_accepted_and_the_next_day_is_refused(self):
        last = booking_routes.last_bookable_day(dt.date.today())
        refused = self.move(day=last + dt.timedelta(days=1))
        self.assertEqual(refused.status_code, 400)
        self.assertIn("5 months", refused.get_json()["error"])


class SameRulesAsBooking(Base):
    def test_rules_that_refuse_a_move(self):
        cases = [("a doctor who is not in the list", dict(doctor_found=False), {}, 400),
                 ("a doctor on leave", dict(leave=True), {}, 409),
                 ("a day the doctor does not work", dict(shifts=[]), {}, 400),
                 ("a time off the 30-minute grid", {}, dict(time="10:10"), 400),
                 ("a time outside the working hours", {}, dict(time="15:00"), 400),
                 ("a day in the past", {}, dict(day=dt.date.today() - dt.timedelta(days=1)), 400),
                 ("a day more than 5 months ahead", {}, dict(day=dt.date.today() + dt.timedelta(days=200)), 400),
                 ("a bad time text", {}, dict(time="9am"), 400)]
        for name, setup, args, status in cases:
            self.setUp()
            for k, v in setup.items():
                setattr(self, k, v)
            self.assertEqual(self.move(**args).status_code, status, name)
            self.assertEqual(self.updated(), [], name)

    def test_a_new_booking_follows_the_same_rules_and_still_works(self):
        body = {"patientId": "PT-2026-0001", "doctor": "Dr. Amina Lin", "date": MON.isoformat(), "time": "10:00"}
        r = self.call("post", "/api/bookings", body)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.get_json()["booking"]["id"], "AP-1013")
        self.setUp()
        self.shifts = []
        self.assertEqual(self.call("post", "/api/bookings", body).status_code, 400)
        self.setUp()
        self.double = True
        self.assertEqual(self.call("post", "/api/bookings", body).status_code, 409)
        self.setUp()
        self.leave = True
        self.assertEqual(self.call("post", "/api/bookings", body).status_code, 409)
        self.setUp()
        self.conn.fail_slot = True
        self.assertEqual(self.call("post", "/api/bookings", body).status_code, 409)


if __name__ == "__main__":
    unittest.main()
