"""Today's clinic in the database (tables appointment and consultation).

    GET  /api/visits/today                 today's visits (what each role may see)
    POST /api/visits/<code>/check-in       patient arrived: Booked -> Waiting, queue number given     (Admin, Receptionist)
    POST /api/visits/<code>/no-show        patient did not come: No show, the time is free again      (Admin, Receptionist)
    POST /api/visits/<code>/notify         reception told a waiting patient about a delay (logged)   (Admin, Receptionist)
    POST /api/visits/call-next             finish the visit in the room, call the next waiting patient (Admin, Doctor)
    PUT  /api/visits/<code>/draft          keep the notes typed so far                                (Admin, Doctor)
    POST /api/visits/<code>/complete       save the consultation, visit becomes Completed             (Admin, Doctor)
    GET  /api/visits/history/<patient>     earlier completed consultations of one patient             (Admin, Doctor)

<code> is the appointment code, for example AP-1001.
A doctor only ever sees and changes their own visits. Reception never receives diagnosis or notes.
Every route checks the role on the server. Every change is written to audit_log.
"""
import calendar
import math
from contextlib import contextmanager
from datetime import date

from flask import Blueprint, jsonify, request

from booking_routes import DOCTOR_NAME, JOINS, _hhmm
from db import execute, get_connection, query
from patient_routes import _age, _deny, _me, is_my_patient

bp = Blueprint("visit_routes", __name__)

VIEW_ROLES = ("Admin", "Receptionist", "Doctor")
DESK_ROLES = ("Admin", "Receptionist")       # check in, no show, tell about a delay
CLINIC_ROLES = ("Admin", "Doctor")           # call next, write and complete the consultation

# follow-up choices on the consultation page: (months, days) after today
FOLLOW_UPS = {"1 week": (0, 7), "2 weeks": (0, 14), "1 month": (1, 0), "3 months": (3, 0)}
STATE = {"Booked": "booked", "Waiting": "wait", "In consultation": "now", "Completed": "done"}
MAX_TEXT = 20000
VITAL_RANGES = {"systolic": (50, 260, "Systolic pressure must be between 50 and 260 mmHg."), "diastolic": (30, 160, "Diastolic pressure must be between 30 and 160 mmHg."), "weight": (0.5, 400, "Weight must be between 0.5 and 400 kg."), "temperature": (30, 45, "Temperature must be between 30 and 45 °C."), "pulse": (20, 250, "Pulse must be between 20 and 250 beats/minute.")}


class Refuse(Exception):
    """Stop the request with a message for the person (nothing is saved)."""
    def __init__(self, message, status=409, errors=None):
        super().__init__(message)
        self.message, self.status, self.errors = message, status, errors


@contextmanager
def _transaction():
    """One database transaction: saved when the block ends well, undone when anything goes wrong."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _log(cur, user_id, action, table, code, details):
    cur.execute("INSERT INTO audit_log (user_id, action, table_name, record_id, details) VALUES (%s, %s, %s, %s, %s)",
                (user_id, action, table, code, details))


# ------------------------------------------------------------------------------ follow-up dates
def _add_months(d, n):
    y, m = d.year + (d.month - 1 + n) // 12, (d.month - 1 + n) % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def _follow_date(label, start):
    if not label:
        return None
    months, days = FOLLOW_UPS[label]
    d = _add_months(start, months) if months else start
    return date.fromordinal(d.toordinal() + days)


def _follow_label(stored, start):
    """The drop-down choice that gives this date ('' when none does)."""
    for label in FOLLOW_UPS:
        if stored and _follow_date(label, start) == stored:
            return label
    return ""


# ------------------------------------------------------------------------------ reading
def _today_visits(me):
    """Today's visits as the pages use them. Reception never selects clinical data; a doctor gets only their own."""
    today = date.today()
    clinical = me["role"] in CLINIC_ROLES
    if clinical:
        clinical_fields = ("c.diagnosis, c.diagnosis_code, c.notes, c.treatment, c.follow_up_date, "
                           "dc.title AS diagnosis_title, vs.systolic, vs.diastolic, vs.weight_kg, vs.temperature_c, vs.pulse, ")
        clinical_joins = ("LEFT JOIN diagnosis_code dc ON dc.code = c.diagnosis_code "
                          "LEFT JOIN vital_sign vs ON vs.appointment_id = a.appointment_id ")
    else:
        clinical_fields = ("NULL AS diagnosis, NULL AS diagnosis_code, NULL AS notes, NULL AS treatment, "
                           "NULL AS follow_up_date, NULL AS diagnosis_title, NULL AS systolic, NULL AS diastolic, "
                           "NULL AS weight_kg, NULL AS temperature_c, NULL AS pulse, ")
        clinical_joins = ""
    sql = ("SELECT a.appointment_code, a.appointment_time, a.reason, a.status, a.queue_ticket, "
           "p.patient_code, p.full_name, p.date_of_birth, " + DOCTOR_NAME + " AS doctor, "
           "(SELECT GROUP_CONCAT(al.substance ORDER BY al.substance SEPARATOR ', ') FROM allergy al WHERE al.patient_id = p.patient_id) AS allergies, "
           "(SELECT COUNT(*) FROM audit_log g WHERE g.action = 'VISIT_DELAY_NOTICE' AND g.record_id = a.appointment_code) AS told, "
           "c.record_code, c.is_complete, " + clinical_fields +
           "TIMESTAMPDIFF(SECOND, c.started_at, NOW()) AS secs " + JOINS +
           "LEFT JOIN consultation c ON c.consultation_id = "
           "(SELECT MAX(c2.consultation_id) FROM consultation c2 WHERE c2.appointment_id = a.appointment_id) " +
           clinical_joins +
           "WHERE a.appointment_date = %s AND a.status NOT IN ('Cancelled', 'No show') ")
    args = [today]
    if me["role"] == "Doctor":
        sql += "AND s.user_id = %s "
        args.append(me["user_id"])
    out = []
    for r in query(sql + "ORDER BY a.appointment_time, a.appointment_id", args):
        state = STATE[r["status"]]
        v = {"id": r["appointment_code"], "time": _hhmm(r["appointment_time"]), "who": r["full_name"], "why": r["reason"],
             "age": _age(r["date_of_birth"]), "pid": r["patient_code"], "allergy": r["allergies"] or "",
             "rec": r["record_code"] or "", "state": state, "ticket": r["queue_ticket"], "doctor": r["doctor"],
             "notified": state == "wait" and bool(r["told"])}
        if state == "now":
            v["secs"] = max(0, int(r["secs"] or 0))
        if state == "done":
            v["incomplete"] = not r["is_complete"]
        if clinical and r["record_code"] and state in ("now", "done"):
            notes = {"dx": r["diagnosis"] or "", "diagnosis_code": r.get("diagnosis_code") or "",
                     "notes": r["notes"] or "", "treatment": r["treatment"] or "",
                     "followup": _follow_label(r["follow_up_date"], today),
                     "systolic": r.get("systolic"), "diastolic": r.get("diastolic"),
                     "weight": r.get("weight_kg"), "temperature": r.get("temperature_c"), "pulse": r.get("pulse")}
            if state == "now":
                v["draft"] = notes
            elif not v["incomplete"]:
                v.update(notes)
        out.append(v)
    return out


def _answer(me, **extra):
    return jsonify(ok=True, visits=_today_visits(me), **extra)


def _fail(me, e):
    body = {"ok": False, "error": e.message}
    if e.errors:
        body["errors"] = e.errors
    if e.status in (404, 409) and me:             # the page was out of date: send the fresh list with the message
        body["visits"] = _today_visits(me)
    return jsonify(body), e.status


def _find(cur, me, code):
    """Lock one visit for this change. Doctors can only reach their own; anything else looks like 'not found'."""
    cur.execute(
        "SELECT a.appointment_id, a.appointment_date, a.status, a.doctor_id, a.queue_ticket, "
        "p.patient_code, p.full_name, p.status AS pstatus, s.user_id AS doctor_user "
        "FROM appointment a JOIN patient p ON p.patient_id = a.patient_id JOIN staff s ON s.staff_id = a.doctor_id "
        "WHERE a.appointment_code = %s FOR UPDATE", (code,))
    v = cur.fetchone()
    if not v or (me["role"] == "Doctor" and v["doctor_user"] != me["user_id"]):
        raise Refuse("This visit no longer exists.", 404)
    if v["appointment_date"] != date.today():
        raise Refuse("This is not a visit for today.", 409)
    v["code"] = code
    return v


def _new_record_code(cur):
    year = date.today().year
    cur.execute("SELECT COALESCE(MAX(CAST(SUBSTRING_INDEX(record_code, '-', -1) AS UNSIGNED)), 0) + 1 AS n "
                "FROM consultation WHERE record_code LIKE %s FOR UPDATE", ("CN-%d-%%" % year,))
    return "CN-%d-%04d" % (year, cur.fetchone()["n"])


def _notes_from(body):
    """The four fields of the consultation form, trimmed. Returns (dx, notes, treatment, followup)."""
    def text(k):
        return str(body.get(k) or "").strip()
    return text("dx"), text("notes"), text("treatment"), text("followup")



def _clinical_from(body):
    """Read and validate optional vitals and an optional ICD-10 code."""
    errors, values = {}, {}
    for key, (low, high, message) in VITAL_RANGES.items():
        raw = body.get(key)
        if raw is None or str(raw).strip() == "":
            values[key] = None
            continue
        try:
            number = float(raw)
        except (TypeError, ValueError):
            errors[key] = "Enter a valid number."
            continue
        if not math.isfinite(number) or number < low or number > high:
            errors[key] = message
            continue
        if key in ("systolic", "diastolic", "pulse") and not number.is_integer():
            errors[key] = "Enter a whole number."
            continue
        values[key] = int(number) if key in ("systolic", "diastolic", "pulse") else number
    if (values.get("systolic") is None) != (values.get("diastolic") is None):
        errors["systolic"] = errors["diastolic"] = "Enter both systolic and diastolic pressure, or leave both empty."
    elif values.get("systolic") is not None and values["diastolic"] >= values["systolic"]:
        errors["diastolic"] = "Diastolic pressure must be lower than systolic pressure."
    code = str(body.get("diagnosis_code") or "").strip().upper() or None
    return values, code, errors


def _save_vitals(cur, appointment_id, values):
    cur.execute("SELECT vital_id FROM vital_sign WHERE appointment_id = %s FOR UPDATE", (appointment_id,))
    old = cur.fetchone()
    params = (values["systolic"], values["diastolic"], values["weight"], values["temperature"], values["pulse"], appointment_id)
    if old:
        cur.execute("UPDATE vital_sign SET systolic = %s, diastolic = %s, weight_kg = %s, temperature_c = %s, pulse = %s WHERE appointment_id = %s", params)
    else:
        cur.execute("INSERT INTO vital_sign (systolic, diastolic, weight_kg, temperature_c, pulse, appointment_id) VALUES (%s, %s, %s, %s, %s, %s)", params)


def _valid_diagnosis_code(cur, code):
    if not code:
        return
    cur.execute("SELECT code FROM diagnosis_code WHERE code = %s COLLATE utf8mb4_unicode_ci", (code,))
    if not cur.fetchone():
        raise Refuse("Choose a diagnosis code from the search results.", 400, {"diagnosis_code": "This diagnosis code is not in the approved list."})

# ------------------------------------------------------------------------------ list
@bp.get("/api/visits/today")
def today():
    me = _me()
    denied = _deny(me, VIEW_ROLES)
    if denied:
        return denied
    return _answer(me, date=date.today().isoformat())


# ------------------------------------------------------------------------------ reception
@bp.post("/api/visits/<code>/check-in")
def check_in(code):
    me = _me()
    denied = _deny(me, DESK_ROLES)
    if denied:
        return denied
    try:
        with _transaction() as cur:
            v = _find(cur, me, code)
            if v["status"] == "Waiting":
                raise Refuse(v["full_name"] + " is already checked in.")
            if v["status"] != "Booked":
                raise Refuse("This visit has already started, finished or been cancelled.")
            if v["pstatus"] == "Inactive":
                raise Refuse(v["full_name"] + " is inactive. Activate the patient first.", 400)
            # the next queue number for this doctor today (rows are locked, so two check-ins never get the same number)
            cur.execute("SELECT COALESCE(MAX(queue_ticket), 0) + 1 AS n FROM appointment "
                        "WHERE doctor_id = %s AND appointment_date = %s FOR UPDATE", (v["doctor_id"], date.today()))
            ticket = cur.fetchone()["n"]
            cur.execute("UPDATE appointment SET status = 'Waiting', queue_ticket = %s WHERE appointment_id = %s",
                        (ticket, v["appointment_id"]))
            _log(cur, me["user_id"], "VISIT_CHECKIN", "appointment", code, "%s queue number %d" % (v["patient_code"], ticket))
    except Refuse as e:
        return _fail(me, e)
    return _answer(me, visit=_one(me, code))


@bp.post("/api/visits/<code>/no-show")
def no_show(code):
    me = _me()
    denied = _deny(me, DESK_ROLES)
    if denied:
        return denied
    try:
        with _transaction() as cur:
            v = _find(cur, me, code)
            if v["status"] not in ("Booked", "Waiting"):
                raise Refuse("This visit has already started, finished or been cancelled.")
            cur.execute("UPDATE appointment SET status = 'No show', queue_ticket = NULL WHERE appointment_id = %s", (v["appointment_id"],))
            _log(cur, me["user_id"], "VISIT_NOSHOW", "appointment", code, v["patient_code"])
    except Refuse as e:
        return _fail(me, e)
    return _answer(me)


@bp.post("/api/visits/<code>/notify")
def notify(code):
    me = _me()
    denied = _deny(me, DESK_ROLES)
    if denied:
        return denied
    try:
        with _transaction() as cur:
            v = _find(cur, me, code)
            if v["status"] != "Waiting":
                raise Refuse("This patient is not waiting any more.")
            cur.execute("SELECT 1 FROM audit_log WHERE action = 'VISIT_DELAY_NOTICE' AND record_id = %s", (code,))
            if not cur.fetchone():
                _log(cur, me["user_id"], "VISIT_DELAY_NOTICE", "appointment", code, v["patient_code"])
    except Refuse as e:
        return _fail(me, e)
    return _answer(me, visit=_one(me, code))


# ------------------------------------------------------------------------------ doctor
def _doctor_id(cur, me, name):
    """A doctor works on their own day. The administrator chooses a doctor by name."""
    if me["role"] == "Doctor":
        cur.execute("SELECT s.staff_id FROM staff s JOIN doctor d ON d.staff_id = s.staff_id WHERE s.user_id = %s AND s.is_active",
                    (me["user_id"],))
    else:
        cur.execute("SELECT s.staff_id FROM doctor d JOIN staff s ON s.staff_id = d.staff_id JOIN user_account du ON du.user_id = s.user_id "
                    "WHERE s.is_active AND " + DOCTOR_NAME + " = %s", (str(name or ""),))
    row = cur.fetchone()
    if not row:
        raise Refuse("Choose a doctor from the list.", 400)
    return row["staff_id"]


@bp.post("/api/visits/call-next")
def call_next():
    me = _me()
    denied = _deny(me, CLINIC_ROLES)
    if denied:
        return denied
    body = request.get_json(silent=True) or {}
    finished = None
    called_code = None
    try:
        with _transaction() as cur:
            doctor = _doctor_id(cur, me, body.get("doctor"))
            cur.execute("SELECT a.appointment_id, a.appointment_code, a.status, a.queue_ticket, p.full_name "
                        "FROM appointment a JOIN patient p ON p.patient_id = a.patient_id "
                        "WHERE a.doctor_id = %s AND a.appointment_date = %s AND a.status IN ('Waiting', 'In consultation') FOR UPDATE",
                        (doctor, date.today()))
            rows = cur.fetchall()
            room = [r for r in rows if r["status"] == "In consultation"]
            # The page says who it thinks is in the room. If that is out of date (a double click, another screen), do nothing.
            if "current" in body and (body.get("current") or None) != (room[0]["appointment_code"] if room else None):
                raise Refuse("The room changed while this page was open. The list was refreshed. Please check and try again.")

            for r in room:                                   # whoever is still in the room is marked "not completed"
                cur.execute("UPDATE appointment SET status = 'Completed' WHERE appointment_id = %s", (r["appointment_id"],))
                cur.execute("UPDATE consultation SET ended_at = NOW(), is_complete = 0 "
                            "WHERE appointment_id = %s AND is_complete = 0 AND ended_at IS NULL", (r["appointment_id"],))
                _log(cur, me["user_id"], "CONSULT_INCOMPLETE", "consultation", r["appointment_code"], "next patient called before it was completed")
                finished = {"id": r["appointment_code"], "who": r["full_name"]}

            waiting = sorted((r for r in rows if r["status"] == "Waiting"), key=lambda r: r["queue_ticket"] or 0)
            if waiting:
                nxt = waiting[0]
                cur.execute("UPDATE appointment SET status = 'In consultation' WHERE appointment_id = %s", (nxt["appointment_id"],))
                cur.execute("SELECT consultation_id FROM consultation WHERE appointment_id = %s ORDER BY consultation_id DESC LIMIT 1 FOR UPDATE",
                            (nxt["appointment_id"],))
                old = cur.fetchone()
                if old:
                    cur.execute("UPDATE consultation SET started_at = NOW(), ended_at = NULL, is_complete = 0 WHERE consultation_id = %s",
                                (old["consultation_id"],))
                else:
                    cur.execute("INSERT INTO consultation (record_code, appointment_id, diagnosis, notes, treatment, started_at, is_complete) "
                                "VALUES (%s, %s, '', '', '', NOW(), 0)", (_new_record_code(cur), nxt["appointment_id"]))
                _log(cur, me["user_id"], "VISIT_CALL", "appointment", nxt["appointment_code"], "queue number %s" % nxt["queue_ticket"])
                called_code = nxt["appointment_code"]
    except Refuse as e:
        return _fail(me, e)
    visits = _today_visits(me)
    called = next((v for v in visits if v["id"] == called_code), None)
    return jsonify(ok=True, visits=visits, finished=finished, called=called)


@bp.put("/api/visits/<code>/draft")
def draft(code):
    me = _me()
    denied = _deny(me, CLINIC_ROLES)
    if denied:
        return denied
    body = request.get_json(silent=True) or {}
    dx, notes, treatment, followup = _notes_from(body)
    vitals, diagnosis_code, errors = _clinical_from(body)
    if errors:
        return jsonify(ok=False, error="Please correct the highlighted vital fields.", errors=errors), 400
    try:
        with _transaction() as cur:
            v = _find(cur, me, code)
            if v["status"] != "In consultation":
                raise Refuse("This consultation is not open any more, so the notes were not saved.")
            _valid_diagnosis_code(cur, diagnosis_code)
            cur.execute("UPDATE consultation SET diagnosis = %s, diagnosis_code = %s, notes = %s, treatment = %s, follow_up_date = %s "
                        "WHERE appointment_id = %s AND is_complete = 0",
                        (dx[:255], diagnosis_code, notes[:MAX_TEXT], treatment[:MAX_TEXT],
                         _follow_date(followup, date.today()) if followup in FOLLOW_UPS else None, v["appointment_id"]))
            _save_vitals(cur, v["appointment_id"], vitals)
            _log(cur, me["user_id"], "CONSULT_DRAFT_SAVE", "consultation", code, "consultation draft and optional vitals saved")
    except Refuse as e:
        return _fail(me, e)
    return jsonify(ok=True)


@bp.post("/api/visits/<code>/complete")
def complete(code):
    me = _me()
    denied = _deny(me, CLINIC_ROLES)
    if denied:
        return denied
    body = request.get_json(silent=True) or {}
    dx, notes, treatment, followup = _notes_from(body)
    vitals, diagnosis_code, vital_errors = _clinical_from(body)

    errors = dict(vital_errors)                                       # the same rules as the consultation page
    if not dx:
        errors["dx"] = "Add the diagnosis before completing."
    elif sum(ch.isalpha() for ch in dx) < 3:
        errors["dx"] = "The diagnosis is too short."
    elif len(dx) > 255:
        errors["dx"] = "The diagnosis is too long (255 characters at most)."
    if len(notes) < 10:
        errors["notes"] = "Write a short note, at least 10 characters."
    elif len(notes) > MAX_TEXT:
        errors["notes"] = "The notes are too long."
    if len(treatment) > MAX_TEXT:
        errors["treatment"] = "The treatment text is too long."
    if followup and followup not in FOLLOW_UPS:
        errors["followup"] = "Choose a follow-up from the list."
    if errors:
        return jsonify(ok=False, error="Please correct the highlighted fields.", errors=errors), 400

    try:
        with _transaction() as cur:
            v = _find(cur, me, code)
            if v["status"] != "In consultation":
                raise Refuse("This consultation is not open any more, so it could not be completed.")
            follow = _follow_date(followup, date.today())
            _valid_diagnosis_code(cur, diagnosis_code)
            cur.execute("SELECT consultation_id, record_code FROM consultation WHERE appointment_id = %s ORDER BY consultation_id DESC LIMIT 1 FOR UPDATE",
                        (v["appointment_id"],))
            row = cur.fetchone()
            if row:
                cur.execute("UPDATE consultation SET diagnosis = %s, diagnosis_code = %s, notes = %s, treatment = %s, follow_up_date = %s, "
                            "ended_at = NOW(), is_complete = 1 WHERE consultation_id = %s",
                            (dx, diagnosis_code, notes, treatment, follow, row["consultation_id"]))
                record = row["record_code"]
            else:                                         # should not happen: the row is made when the patient is called
                record = _new_record_code(cur)
                cur.execute("INSERT INTO consultation (record_code, appointment_id, diagnosis, diagnosis_code, notes, treatment, follow_up_date, started_at, ended_at, is_complete) "
                            "VALUES (%s, %s, %s, %s, %s, %s, %s, NOW(), NOW(), 1)", (record, v["appointment_id"], dx, diagnosis_code, notes, treatment, follow))
            _save_vitals(cur, v["appointment_id"], vitals)
            _log(cur, me["user_id"], "VITALS_SAVE", "vital_sign", code, "consultation vitals saved")
            cur.execute("UPDATE appointment SET status = 'Completed' WHERE appointment_id = %s", (v["appointment_id"],))
            # the audit log never holds clinical text, only who and which record
            _log(cur, me["user_id"], "CONSULT_COMPLETE", "consultation", code, "%s record %s" % (v["patient_code"], record))
    except Refuse as e:
        return _fail(me, e)
    return _answer(me)


@bp.get("/api/diagnosis-codes")
def diagnosis_codes():
    me = _me()
    denied = _deny(me, CLINIC_ROLES)
    if denied:
        return denied
    term = str(request.args.get("q") or "").strip()[:80]
    if len(term) < 2:
        return jsonify(ok=True, codes=[])
    rows = query("SELECT code, title FROM diagnosis_code WHERE code LIKE %s COLLATE utf8mb4_unicode_ci "
                 "OR title LIKE %s COLLATE utf8mb4_unicode_ci ORDER BY code LIMIT 15", ("%" + term + "%", "%" + term + "%"))
    return jsonify(ok=True, codes=[{"code": r["code"], "title": r["title"]} for r in rows])


@bp.get("/api/visits/history/<patient_code>")
def history(patient_code):
    me = _me()
    denied = _deny(me, CLINIC_ROLES)
    if denied:
        return denied
    # A doctor may only read the history of a patient who has a visit with them.
    if me["role"] == "Doctor" and not is_my_patient(me["user_id"], patient_code):
        return jsonify(ok=False, error="This patient is not one of your patients."), 403
    try:                                       # every look at a patient's diagnoses is written to the audit log
        execute("INSERT INTO audit_log (user_id, action, table_name, record_id, details) "
                "VALUES (%s, 'HISTORY_VIEW', 'consultation', %s, %s)", (me["user_id"], patient_code, me["role"]))
    except Exception:
        pass                                   # a logging problem must never block the doctor
    rows = query("SELECT a.appointment_date AS d, a.reason, c.diagnosis, c.diagnosis_code, dc.title AS diagnosis_title, "
                 "vs.systolic, vs.diastolic, vs.weight_kg, vs.temperature_c, vs.pulse FROM consultation c "
                 "JOIN appointment a ON a.appointment_id = c.appointment_id JOIN patient p ON p.patient_id = a.patient_id "
                 "LEFT JOIN diagnosis_code dc ON dc.code = c.diagnosis_code LEFT JOIN vital_sign vs ON vs.appointment_id = a.appointment_id "
                 "WHERE p.patient_code = %s AND c.is_complete = 1 AND a.status = 'Completed' "
                 "ORDER BY a.appointment_date DESC, c.consultation_id DESC LIMIT 10", (patient_code,))
    return jsonify(ok=True, history=[{"date": r["d"].isoformat(), "what": r["reason"], "dx": r["diagnosis"],
                                     "diagnosis_code": r.get("diagnosis_code"), "diagnosis_title": r.get("diagnosis_title"),
                                     "vitals": {"systolic": r.get("systolic"), "diastolic": r.get("diastolic"), "weight": r.get("weight_kg"),
                                                "temperature": r.get("temperature_c"), "pulse": r.get("pulse")}} for r in rows])


def _one(me, code):
    return next((v for v in _today_visits(me) if v["id"] == code), None)
