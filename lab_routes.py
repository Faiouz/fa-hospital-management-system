"""Laboratory in the database (tables lab_request and lab_test).

    GET  /api/labs                    open requests and results of the last 7 days, plus the list of tests
    POST /api/labs                    a doctor requests a test for a patient            (Doctor)
    POST /api/labs/<id>/collect       Requested -> Sample collected                     (Lab)
    POST /api/labs/<id>/start         Sample collected -> In analysis                   (Lab)
    POST /api/labs/<id>/result        In analysis -> Result ready, with result text     (Lab)

Reference ranges (database/20_lab_reference_ranges.sql): for a test that has a range for this patient's sex and age, the
technician sends the measured number ("value") and the SERVER sets the flag (Low / Normal / High / Critical low /
Critical high); "abnormal" is then every flag except Normal and whatever the browser sent is ignored. For a test without a
range everything works as before (result text + the "abnormal" tick). Without the SQL file the old way is used everywhere.
A doctor only sees the requests they made. The laboratory sees every request. The administrator can look but not change.
Every route checks the role on the server. Every change is written to audit_log (never the result text).
"""
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from flask import Blueprint, jsonify, request

from booking_routes import DOCTOR_NAME
from db import query
from notification_routes import notify_role, notify_user
from patient_routes import _deny, _me
from visit_routes import Refuse, _log, _transaction

bp = Blueprint("lab_routes", __name__)

VIEW_ROLES = ("Admin", "Doctor", "Lab")
REQUEST_ROLES = ("Doctor",)
BENCH_ROLES = ("Lab",)
MAX_RESULT = 2000
STAGE = {"Requested": 1, "Sample collected": 2, "In analysis": 3, "Result ready": 4}
MAX_VALUE = Decimal("1000000")
_READY = False                      # becomes True once database/20_lab_reference_ranges.sql has been run (a "no" is never remembered)

RANGE_SQL = ("SELECT unit, low_value, high_value, critical_low, critical_high, sex FROM lab_reference_range "
             "WHERE lab_test_id = %s AND sex IN ('Any', %s) AND %s BETWEEN age_min_years AND age_max_years "
             "ORDER BY (sex = 'Any'), range_id LIMIT 1")          # a range made for the patient's sex wins over an 'Any' range
READY_SQL = ("SELECT (SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = DATABASE() "
             "AND table_name = 'lab_request' AND column_name = 'result_flag') AS a, "
             "(SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = DATABASE() "
             "AND table_name = 'lab_reference_range') AS b")


def _ready(cur=None):
    """True when the reference-range tables and columns exist. Asks the database inside the open transaction (cur) or by itself."""
    global _READY
    if _READY:
        return True
    try:
        if cur is not None:
            cur.execute(READY_SQL)
            row = cur.fetchone()
        else:
            rows = query(READY_SQL)
            row = rows[0] if rows else None
    except Exception:
        return False
    _READY = bool(row and row["a"] and row["b"])
    return _READY


def _age(dob, today=None):
    today = today or date.today()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def _sex(gender):
    return gender if gender in ("Female", "Male") else "Any"       # "Other" or empty can only match an 'Any' range


def flag_for(value, rng):
    """The flag for a number: 'Critical low', 'Low', 'Normal', 'High' or 'Critical high'. Pure function (no database)."""
    value = Decimal(value)
    if rng.get("critical_low") is not None and value < rng["critical_low"]:
        return "Critical low"
    if rng.get("critical_high") is not None and value > rng["critical_high"]:
        return "Critical high"
    if rng.get("low_value") is not None and value < rng["low_value"]:
        return "Low"
    if rng.get("high_value") is not None and value > rng["high_value"]:
        return "High"
    return "Normal"


def _fmt(d):
    """9.80 -> '9.8', 100.00 -> '100'."""
    t = format(Decimal(d).quantize(Decimal("0.01")), "f")
    return t.rstrip("0").rstrip(".") if "." in t else t


def range_text(low, high):
    if low is not None and high is not None:
        return "%s-%s" % (_fmt(low), _fmt(high))
    if high is not None:
        return "up to " + _fmt(high)
    if low is not None:
        return "at least " + _fmt(low)
    return ""


def _num(d):
    return None if d is None else float(d)


def _find_range(run, test_id, gender, dob):
    """The range that fits this patient, or None. run(sql, args) must give back one row (a dict) or None."""
    if not dob:
        return None
    return run(RANGE_SQL, (test_id, _sex(gender), _age(dob)))


def _range_json(r):
    if not r:
        return None
    return {"unit": r["unit"], "low": _num(r["low_value"]), "high": _num(r["high_value"]),
            "criticalLow": _num(r["critical_low"]), "criticalHigh": _num(r["critical_high"])}


def _first(sql, args):
    rows = query(sql, args)
    return rows[0] if rows else None


def _labs(me):
    ready = _ready()
    sql = ("SELECT r.lab_request_id AS id, t.name AS test, p.patient_code, p.full_name, r.status, r.is_abnormal, r.result_text, "
           + ("r.lab_test_id, p.date_of_birth, p.gender, r.result_value, r.result_unit, r.ref_low, r.ref_high, r.result_flag, " if ready else "")
           + DOCTOR_NAME + " AS doctor "
           "FROM lab_request r JOIN lab_test t ON t.lab_test_id = r.lab_test_id JOIN patient p ON p.patient_id = r.patient_id "
           "JOIN staff s ON s.staff_id = r.requested_by JOIN user_account du ON du.user_id = s.user_id "
           "WHERE (r.status <> 'Result ready' OR r.resulted_at >= NOW() - INTERVAL 7 DAY) ")
    args = []
    if me["role"] == "Doctor":
        sql += "AND s.user_id = %s "
        args.append(me["user_id"])
    rows = query(sql + "ORDER BY (r.status = 'Result ready'), r.requested_at, r.lab_request_id", args)
    out = []
    for r in rows:
        item = {"id": r["id"], "test": r["test"], "who": r["full_name"], "pid": r["patient_code"], "stage": STAGE[r["status"]],
                "abnormal": bool(r["is_abnormal"]) and r["status"] == "Result ready", "result": r["result_text"] or "",
                "doctor": r["doctor"]}
        if ready:
            done = r["status"] == "Result ready"
            item["flag"] = r["result_flag"] if done else None
            item["value"] = _num(r["result_value"]) if done else None
            item["unit"] = r["result_unit"] if done else None
            item["low"] = _num(r["ref_low"]) if done else None
            item["high"] = _num(r["ref_high"]) if done else None
            # the range the technician types against (only while the test is in analysis)
            item["range"] = (_range_json(_find_range(_first, r["lab_test_id"], r["gender"], r["date_of_birth"]))
                             if r["status"] == "In analysis" else None)
        out.append(item)
    return out


def _tests():
    return [{"id": t["lab_test_id"], "name": t["name"], "price": t["price_cents"]}
            for t in query("SELECT lab_test_id, name, price_cents FROM lab_test ORDER BY name")]


def _answer(me, **extra):
    return jsonify(ok=True, labs=_labs(me), tests=_tests(), **extra)


def _fail(me, e):
    body = {"ok": False, "error": e.message}
    if e.errors:
        body["errors"] = e.errors
    if e.status in (404, 409) and me:
        body["labs"] = _labs(me)
    return jsonify(body), e.status


@bp.get("/api/labs")
def list_labs():
    me = _me()
    denied = _deny(me, VIEW_ROLES)
    if denied:
        return denied
    return _answer(me)


@bp.post("/api/labs")
def request_test():
    me = _me()
    denied = _deny(me, REQUEST_ROLES)
    if denied:
        return denied
    body = request.get_json(silent=True) or {}
    try:
        test_id = int(body.get("testId"))
    except (TypeError, ValueError):
        test_id = 0
    code = str(body.get("patientId") or "").strip()

    errors = {}
    if test_id < 1:
        errors["testId"] = "Choose a test from the list."
    if not code:
        errors["patientId"] = "Choose a patient."
    if errors:
        return jsonify(ok=False, error="Please correct the highlighted fields.", errors=errors), 400

    try:
        with _transaction() as cur:
            cur.execute("SELECT s.staff_id FROM staff s JOIN doctor d ON d.staff_id = s.staff_id "
                        "WHERE s.user_id = %s AND s.is_active", (me["user_id"],))
            doctor = cur.fetchone()
            if not doctor:
                raise Refuse("Your doctor profile was not found.", 403)
            cur.execute("SELECT lab_test_id, name FROM lab_test WHERE lab_test_id = %s", (test_id,))
            test = cur.fetchone()
            if not test:
                raise Refuse("This test does not exist.", 400, {"testId": "Choose a test from the list."})
            cur.execute("SELECT patient_id, patient_code, full_name, status FROM patient WHERE patient_code = %s", (code,))
            patient = cur.fetchone()
            if not patient:
                raise Refuse("This patient no longer exists.", 404)
            if patient["status"] == "Inactive":
                raise Refuse(patient["full_name"] + " is inactive. Activate the patient first.", 400)
            # the same test for the same patient is not requested twice while the first one is still open
            cur.execute("SELECT 1 FROM lab_request WHERE patient_id = %s AND lab_test_id = %s AND status <> 'Result ready' "
                        "FOR UPDATE", (patient["patient_id"], test_id))
            if cur.fetchone():
                raise Refuse(test["name"] + " is already requested for " + patient["full_name"] + ".")
            cur.execute("INSERT INTO lab_request (lab_test_id, patient_id, requested_by, status, is_abnormal, requested_at) "
                        "VALUES (%s, %s, %s, 'Requested', 0, NOW())",
                        (test_id, patient["patient_id"], doctor["staff_id"]))
            new_id = cur.lastrowid
            _log(cur, me["user_id"], "LAB_REQUEST", "lab_request", str(new_id), "%s %s" % (patient["patient_code"], test["name"]))
            # tell the laboratory (the bell icon): a new test is waiting
            notify_role(cur, "Lab", "lab_request", "New test requested: %s for %s (%s)" % (test["name"], patient["full_name"], patient["patient_code"]),
                        "lab.html")
    except Refuse as e:
        return _fail(me, e)
    return _answer(me, id=new_id)


def _lock(cur, lab_id):
    cur.execute("SELECT r.lab_request_id, r.status, p.patient_code, t.name AS test "
                "FROM lab_request r JOIN lab_test t ON t.lab_test_id = r.lab_test_id "
                "JOIN patient p ON p.patient_id = r.patient_id WHERE r.lab_request_id = %s FOR UPDATE", (lab_id,))
    row = cur.fetchone()
    if not row:
        raise Refuse("This test request no longer exists.", 404)
    return row


def _move(lab_id, before, after, action, sql, extra_args=()):
    """Bench work: one step forward, only from the status it must come from."""
    me = _me()
    denied = _deny(me, BENCH_ROLES)
    if denied:
        return denied
    try:
        with _transaction() as cur:
            row = _lock(cur, lab_id)
            if row["status"] != before:
                raise Refuse("This test is already at a later step, or is not ready for this step. The list was refreshed.")
            cur.execute(sql, (after,) + tuple(extra_args) + (lab_id,))
            _log(cur, me["user_id"], action, "lab_request", str(lab_id), "%s %s" % (row["patient_code"], row["test"]))
    except Refuse as e:
        return _fail(me, e)
    return _answer(me)


@bp.post("/api/labs/<int:lab_id>/collect")
def collect(lab_id):
    return _move(lab_id, "Requested", "Sample collected", "LAB_COLLECT",
                 "UPDATE lab_request SET status = %s WHERE lab_request_id = %s")


@bp.post("/api/labs/<int:lab_id>/start")
def start(lab_id):
    return _move(lab_id, "Sample collected", "In analysis", "LAB_START",
                 "UPDATE lab_request SET status = %s WHERE lab_request_id = %s")


@bp.post("/api/labs/<int:lab_id>/result")
def result(lab_id):
    me = _me()
    denied = _deny(me, BENCH_ROLES)
    if denied:
        return denied
    body = request.get_json(silent=True) or {}
    text = str(body.get("result") or "").strip()                    # the result text, or (with a number) an optional note
    abnormal = 1 if body.get("abnormal") is True else 0
    value = None
    raw = body.get("value")
    if isinstance(raw, bool) or (raw not in (None, "") and not isinstance(raw, (str, int, float))):
        return jsonify(ok=False, error="Please correct the highlighted fields.",
                       errors={"value": "Enter a number, for example 9.8."}), 400
    if raw not in (None, ""):
        shown = str(raw).strip().replace(",", ".")
        # plain digits only: no sign, no "1e5", no "NaN", no spaces inside
        if not re.fullmatch(r"\d{1,7}(\.\d+)?", shown):
            return jsonify(ok=False, error="Please correct the highlighted fields.",
                           errors={"value": "Enter a number, for example 9.8."}), 400
        value = Decimal(shown)
        if value > MAX_VALUE:
            return jsonify(ok=False, error="Please correct the highlighted fields.",
                           errors={"value": "Enter a number, for example 9.8."}), 400
        if value != value.quantize(Decimal("0.01")):
            return jsonify(ok=False, error="Please correct the highlighted fields.",
                           errors={"value": "Use at most 2 decimals."}), 400
    if value is None and len(text) < 2:
        return jsonify(ok=False, error="Please correct the highlighted fields.",
                       errors={"result": "Write the result before saving."}), 400
    if len(text) > MAX_RESULT:
        return jsonify(ok=False, error="Please correct the highlighted fields.",
                       errors={"result": "The result is too long (%d characters at most)." % MAX_RESULT}), 400
    try:
        with _transaction() as cur:
            row = _lock(cur, lab_id)
            if row["status"] != "In analysis":
                raise Refuse("This test is not in analysis, so the result was not saved. The list was refreshed.")

            rng = None
            if _ready(cur):                                         # is there a reference range for this test and this patient?
                cur.execute("SELECT r.lab_test_id AS tid, p.date_of_birth AS dob, p.gender AS gender "
                            "FROM lab_request r JOIN patient p ON p.patient_id = r.patient_id WHERE r.lab_request_id = %s", (lab_id,))
                info = cur.fetchone()
                if info:
                    def run(sql, args):
                        cur.execute(sql, args)
                        return cur.fetchone()
                    rng = _find_range(run, info["tid"], info["gender"], info["dob"])

            flag = None
            if rng:
                if value is None:
                    raise Refuse("Please correct the highlighted fields.", 400, {"value": "Enter the measured value."})
                flag = flag_for(value, rng)                         # the server decides; the "abnormal" tick of the browser is ignored
                abnormal = 0 if flag == "Normal" else 1
                shown = "%s %s %s (reference %s): %s" % (row["test"], _fmt(value), rng["unit"],
                                                         range_text(rng["low_value"], rng["high_value"]) or "none", flag)
                final = shown + ("\n" + text if text else "")
                cur.execute("UPDATE lab_request SET status = 'Result ready', result_text = %s, is_abnormal = %s, resulted_at = NOW(), "
                            "result_value = %s, result_unit = %s, ref_low = %s, ref_high = %s, result_flag = %s "
                            "WHERE lab_request_id = %s",
                            (final, abnormal, value, rng["unit"], rng["low_value"], rng["high_value"], flag, lab_id))
            else:                                                   # no range: the old way, the technician decides
                if len(text) < 2:
                    raise Refuse("Please correct the highlighted fields.", 400, {"result": "Write the result before saving."})
                cur.execute("UPDATE lab_request SET status = 'Result ready', result_text = %s, is_abnormal = %s, resulted_at = NOW() "
                            "WHERE lab_request_id = %s", (text, abnormal, lab_id))
            # the audit log never holds the result text or the number
            _log(cur, me["user_id"], "LAB_RESULT", "lab_request", str(lab_id),
                 "%s %s%s%s" % (row["patient_code"], row["test"], " abnormal" if abnormal else "",
                                (" " + flag) if abnormal and flag else ""))
            # tell the doctor who asked for this test (the bell icon). The message never holds the result text or the number.
            cur.execute("SELECT s.user_id AS doctor_user, p.full_name FROM lab_request r JOIN staff s ON s.staff_id = r.requested_by "
                        "JOIN patient p ON p.patient_id = r.patient_id WHERE r.lab_request_id = %s", (lab_id,))
            asker = cur.fetchone()
            if asker:
                notify_user(cur, asker["doctor_user"], "lab_result",
                            "Result ready: %s for %s (%s)%s" % (row["test"], asker["full_name"], row["patient_code"],
                                                                (" - " + flag) if abnormal and flag else (" - abnormal" if abnormal else "")),
                            "lab.html")
    except Refuse as e:
        return _fail(me, e)
    return _answer(me)
