"""Appointments in the database (table appointment).

    GET    /api/bookings          upcoming booked visits (what each role may see) + the busy time slots
    POST   /api/bookings          book a visit          (Admin, Receptionist, Patient for themselves)
    PUT    /api/bookings/<code>   move a booked visit to another doctor, day or time (Admin, Patient for their own;
                                  the Receptionist cannot move a visit for a patient, the Admin does that)
    DELETE /api/bookings/<code>   cancel a booked visit (Admin, Receptionist, Patient for their own)

The database itself refuses two live visits for the same doctor at the same date and time
(UNIQUE key on appointment.live_slot), so two people can never book the same slot.
"""
import json
import re
from datetime import date, datetime, timedelta

import pymysql
from flask import Blueprint, jsonify, request

from db import get_connection, query
from leave_check import on_leave
from patient_routes import _deny, _me

bp = Blueprint("booking_routes", __name__)

LIST_ROLES = ("Admin", "Receptionist", "Doctor", "Patient")
BOOK_ROLES = ("Admin", "Receptionist", "Patient")
RESCHEDULE_ROLES = ("Admin", "Patient")           # the Receptionist can book and cancel, but not move a visit
SLOT_MINUTES = 30
MAX_MONTHS_AHEAD = 5                               # a visit can be booked at most 5 months ahead


def last_bookable_day(today):
    """The last day a visit can be booked: the same day number 5 months from today (31 Aug -> 31 Jan, 30 Sep -> 28/29 Feb)."""
    month_index = today.month - 1 + MAX_MONTHS_AHEAD
    year, month = today.year + month_index // 12, month_index % 12 + 1
    day = today.day
    while True:
        try:
            return date(year, month, day)
        except ValueError:                         # the target month is shorter: use its last day
            day -= 1

DOCTOR_NAME = "CONCAT('Dr. ', du.first_name, ' ', du.last_name)"
JOINS = ("FROM appointment a JOIN patient p ON p.patient_id = a.patient_id "
         "JOIN staff s ON s.staff_id = a.doctor_id JOIN user_account du ON du.user_id = s.user_id ")


def _hhmm(v):
    """pymysql returns a TIME as a timedelta."""
    mins = int(v.total_seconds() // 60) if hasattr(v, "total_seconds") else 0
    return "%02d:%02d" % (mins // 60, mins % 60)


def _minutes(hhmm):
    m = re.fullmatch(r"([01]\d|2[0-3]):([0-5]\d)", hhmm or "")
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def _row(r):
    return {"id": r["id"], "patient": r["pname"], "patientId": r["pid"], "doctor": r["doctor"],
            "date": r["d"].isoformat(), "time": _hhmm(r["t"])}


def _log(cur, user_id, action, code, details):
    cur.execute("INSERT INTO audit_log (user_id, action, table_name, record_id, details) VALUES (%s, %s, 'appointment', %s, %s)",
                (user_id, action, code, details))


def _my_patient(me):
    rows = query("SELECT patient_id, patient_code, full_name, status FROM patient WHERE user_id = %s", (me["user_id"],))
    return rows[0] if rows else None


class _Refuse(Exception):
    """A booking rule was broken. Carries the message for the person and the HTTP status."""
    def __init__(self, message, status):
        super().__init__(message)
        self.message, self.status = message, status


def _check_slot(body, pat, skip_id=None):
    """The rules that every new or moved visit must follow. Returns (doctor, day, clock) or raises _Refuse.
    Used by book() and by reschedule(), so the two can never follow different rules.
    skip_id = the visit that is being moved: it must not count as 'the patient already has a visit'."""
    # Which doctor?
    docs = query("SELECT s.staff_id, " + DOCTOR_NAME + " AS name FROM doctor d JOIN staff s ON s.staff_id = d.staff_id "
                 "JOIN user_account du ON du.user_id = s.user_id WHERE s.is_active AND " + DOCTOR_NAME + " = %s",
                 (str(body.get("doctor") or ""),))
    if not docs:
        raise _Refuse("Choose a doctor from the list.", 400)
    doctor = docs[0]

    # Which day and time?
    try:
        day = date.fromisoformat(str(body.get("date") or ""))
    except ValueError:
        raise _Refuse("Choose a date.", 400)
    today = date.today()
    if day < today:
        raise _Refuse("Choose today or a later date.", 400)
    if day > last_bookable_day(today):
        raise _Refuse("Visits can be booked up to 5 months ahead.", 400)
    at = _minutes(str(body.get("time") or ""))
    if at is None:
        raise _Refuse("Choose a time.", 400)
    if day == today:
        now = datetime.now()
        if at <= now.hour * 60 + now.minute:
            raise _Refuse("This time has passed. Choose a later time.", 400)

    # A doctor on leave cannot be booked, even if the day is one of their working days.
    if on_leave(doctor["staff_id"], day):
        raise _Refuse(doctor["name"] + " is on leave on that day. Choose another date or another doctor.", 409)

    shifts = query("SELECT start_time, end_time FROM doctor_schedule WHERE doctor_id = %s AND weekday = %s",
                   (doctor["staff_id"], day.isoweekday()))
    if not shifts:
        raise _Refuse(doctor["name"] + " does not see patients on that day. Choose another date.", 400)
    on_grid = any(_minutes(_hhmm(s["start_time"])) <= at < _minutes(_hhmm(s["end_time"]))
                  and (at - _minutes(_hhmm(s["start_time"]))) % SLOT_MINUTES == 0 for s in shifts)
    if not on_grid:
        raise _Refuse("That is not one of the doctor's appointment times.", 400)
    clock = "%02d:%02d:00" % (at // 60, at % 60)

    # The patient cannot be in two places at once.
    sql = ("SELECT 1 FROM appointment WHERE patient_id = %s AND appointment_date = %s AND appointment_time = %s "
           "AND status NOT IN ('Cancelled', 'No show')")
    args = [pat["patient_id"], day, clock]
    if skip_id is not None:
        sql += " AND appointment_id <> %s"
        args.append(skip_id)
    if query(sql, args):
        raise _Refuse(pat["full_name"] + " already has a visit at that time.", 409)
    return doctor, day, clock


# ------------------------------------------------------------------------------------------ list
@bp.get("/api/bookings")
def list_bookings():
    me = _me()
    denied = _deny(me, LIST_ROLES)
    if denied:
        return denied

    sql = ("SELECT a.appointment_code AS id, a.appointment_date AS d, a.appointment_time AS t, p.patient_code AS pid, "
           "p.full_name AS pname, " + DOCTOR_NAME + " AS doctor " + JOINS +
           "WHERE a.appointment_date >= CURRENT_DATE() AND a.status = 'Booked' ")
    args = []
    if me["role"] == "Doctor":
        sql += "AND s.user_id = %s "; args.append(me["user_id"])
    elif me["role"] == "Patient":
        sql += "AND p.user_id = %s "; args.append(me["user_id"])
    mine = [_row(r) for r in query(sql + "ORDER BY a.appointment_date, a.appointment_time", args)]

    # Every live visit from today on, with no patient details: the booking page only needs to grey out those times.
    busy = [{"id": r["id"], "doctor": r["doctor"], "date": r["d"].isoformat(), "time": _hhmm(r["t"])} for r in query(
        "SELECT a.appointment_code AS id, a.appointment_date AS d, a.appointment_time AS t, " + DOCTOR_NAME + " AS doctor " + JOINS +
        "WHERE a.appointment_date >= CURRENT_DATE() AND a.status NOT IN ('Cancelled', 'No show')")]
    return jsonify(ok=True, bookings=mine, busy=busy)


# ------------------------------------------------------------------------------------------ book
@bp.post("/api/bookings")
def book():
    me = _me()
    denied = _deny(me, BOOK_ROLES)
    if denied:
        return denied
    body = request.get_json(silent=True) or {}

    # 1. Which patient? A patient can only book for themselves; staff choose.
    if me["role"] == "Patient":
        pat = _my_patient(me)
        if not pat:
            return jsonify(ok=False, error="Your patient record was not found. Please contact reception."), 400
    else:
        rows = query("SELECT patient_id, patient_code, full_name, status FROM patient WHERE patient_code = %s", (str(body.get("patientId") or ""),))
        if not rows:
            return jsonify(ok=False, error="Choose a patient."), 400
        pat = rows[0]
    if pat["status"] == "Inactive":
        return jsonify(ok=False, error=pat["full_name"] + " is inactive, so no new visits can be booked."), 400

    # 2-4. Doctor, day, time and the other rules (shared with reschedule)
    try:
        doctor, day, clock = _check_slot(body, pat)
    except _Refuse as e:
        return jsonify(ok=False, error=e.message), e.status

    # 5. Save it. The UNIQUE key on live_slot is the final word on double booking.
    reason = (str(body.get("reason") or "").strip()[:200]) or "Booked visit"
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            for _ in range(5):
                cur.execute("SELECT COALESCE(MAX(CAST(SUBSTRING(appointment_code, 4) AS UNSIGNED)), 1000) + 1 AS n FROM appointment")
                code = "AP-%d" % cur.fetchone()["n"]
                try:
                    cur.execute(
                        "INSERT INTO appointment (appointment_code, patient_id, doctor_id, appointment_date, appointment_time, reason, status, booked_by) "
                        "VALUES (%s, %s, %s, %s, %s, %s, 'Booked', %s)",
                        (code, pat["patient_id"], doctor["staff_id"], day, clock, reason, me["user_id"]))
                    break
                except pymysql.err.IntegrityError as e:
                    if "uq_appointment_code" in str(e):
                        continue
                    raise
            else:
                raise RuntimeError("Could not create a booking number.")
            _log(cur, me["user_id"], "BOOKING_CREATE", code, "%s with %s on %s %s" % (pat["patient_code"], doctor["name"], day, clock[:5]))
        conn.commit()
    except pymysql.err.IntegrityError:
        conn.rollback()
        return jsonify(ok=False, error="That time was just booked by someone else. Choose another."), 409
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    rec = {"id": code, "patient": pat["full_name"], "patientId": pat["patient_code"], "doctor": doctor["name"],
           "date": day.isoformat(), "time": clock[:5]}
    return jsonify(ok=True, booking=rec), 201


# ------------------------------------------------------------------------------------------ cancel
@bp.delete("/api/bookings/<code>")
def cancel(code):
    me = _me()
    denied = _deny(me, BOOK_ROLES)
    if denied:
        return denied
    rows = query("SELECT a.appointment_id, a.status, p.user_id AS patient_user FROM appointment a "
                 "JOIN patient p ON p.patient_id = a.patient_id WHERE a.appointment_code = %s", (code,))
    # A patient asking about someone else's visit gets the same answer as for a visit that does not exist.
    if not rows or (me["role"] == "Patient" and (rows[0]["patient_user"] is None or rows[0]["patient_user"] != me["user_id"])):
        return jsonify(ok=False, error="This visit no longer exists."), 404
    if rows[0]["status"] != "Booked":
        return jsonify(ok=False, error="This visit has already started or finished, so it cannot be cancelled."), 409
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE appointment SET status = 'Cancelled' WHERE appointment_id = %s", (rows[0]["appointment_id"],))
            _log(cur, me["user_id"], "BOOKING_CANCEL", code, "cancelled by " + me["role"])
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return jsonify(ok=True)


# ------------------------------------------------------------------------------------------ reschedule
@bp.put("/api/bookings/<code>")
def reschedule(code):
    """Move a visit that is still 'Booked'. The visit keeps its number; only the doctor, day and time change.
    The UNIQUE key on live_slot refuses a time that is taken, and the old time becomes free by itself."""
    me = _me()
    denied = _deny(me, RESCHEDULE_ROLES)
    if denied:
        return denied
    body = request.get_json(silent=True) or {}
    rows = query("SELECT a.appointment_id, a.status, a.doctor_id, a.appointment_date AS d, a.appointment_time AS t, "
                 "p.patient_id, p.patient_code, p.full_name, p.user_id AS patient_user, " + DOCTOR_NAME + " AS doctor " + JOINS +
                 "WHERE a.appointment_code = %s", (code,))
    # A patient asking about someone else's visit gets the same answer as for a visit that does not exist.
    if not rows or (me["role"] == "Patient" and (rows[0]["patient_user"] is None or rows[0]["patient_user"] != me["user_id"])):
        return jsonify(ok=False, error="This visit no longer exists."), 404
    old = rows[0]
    if old["status"] != "Booked":
        return jsonify(ok=False, error="This visit has already started or finished, so it cannot be moved."), 409

    try:
        doctor, day, clock = _check_slot(body, old, skip_id=old["appointment_id"])
    except _Refuse as e:
        return jsonify(ok=False, error=e.message), e.status
    if doctor["staff_id"] == old["doctor_id"] and day == old["d"] and clock[:5] == _hhmm(old["t"]):
        return jsonify(ok=False, error="This is already the time of the visit. Choose a different time."), 400

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            # "AND status = 'Booked'": if the patient was checked in a moment ago, nothing is changed.
            changed = cur.execute("UPDATE appointment SET doctor_id = %s, appointment_date = %s, appointment_time = %s "
                                  "WHERE appointment_id = %s AND status = 'Booked'",
                                  (doctor["staff_id"], day, clock, old["appointment_id"]))
            if changed != 1:
                conn.rollback()
                return jsonify(ok=False, error="This visit has already started or finished, so it cannot be moved."), 409
            _log(cur, me["user_id"], "BOOKING_RESCHEDULE", code, "%s: %s %s %s -> %s %s %s" % (
                old["patient_code"], old["doctor"], old["d"].isoformat(), _hhmm(old["t"]), doctor["name"], day, clock[:5]))
        conn.commit()
    except pymysql.err.IntegrityError:
        conn.rollback()
        return jsonify(ok=False, error="That time was just booked by someone else. Choose another."), 409
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    rec = {"id": code, "patient": old["full_name"], "patientId": old["patient_code"], "doctor": doctor["name"],
           "date": day.isoformat(), "time": clock[:5]}
    return jsonify(ok=True, booking=rec)
