"""Staff management in the database (tables user_account, staff, doctor, pharmacist, lab_technician, doctor_schedule, doctor_leave, staff_leave).

    GET    /api/staff                         Admin: every staff member in full. Everyone else who is logged in: only the doctors (name, active, on leave today)
    POST   /api/staff                         create an account + staff row + the role table                       (Admin)
    PUT    /api/staff/<code>                  change details, department, active / inactive                        (Admin)
    POST   /api/staff/<code>/password         set a new temporary password                                         (Admin)
    PUT    /api/staff/<code>/schedule         replace the working days and hours of a doctor                       (Admin)
    POST   /api/staff/<code>/leave            add leave for any staff member except administrators                                   (Admin, or the staff member for themself; the administrators get a bell message)
    DELETE /api/staff/<code>/leave/<id>       remove leave                                                         (Admin, or the staff member for themself)

Leave of doctors is kept in doctor_leave (the booking pages and the assistant read it). Leave of everybody else is kept in
staff_leave (database/21_staff_leave_all.sql). Only a doctor's leave is refused while visits are booked in it.

Staff are never deleted: their visits, prescriptions and invoices point to them. They are made inactive and can no longer log in.
Every route checks the role on the server. Every change is written to audit_log (never a password).
"""
import json
import re
from datetime import date, datetime, timedelta

import bcrypt
from flask import Blueprint, jsonify, request
from pymysql.err import IntegrityError, ProgrammingError

from db import query
from notification_routes import notify_role
from patient_routes import _deny, _me
from visit_routes import Refuse, _log, _transaction

bp = Blueprint("staff_routes", __name__)

EVERYONE = ("Admin", "Doctor", "Receptionist", "Lab", "Pharmacist", "Billing", "Patient", "Visitor")
ADMIN = ("Admin",)
LEAVE_ROLES = ("Admin", "Doctor", "Receptionist", "Lab", "Pharmacist", "Billing")      # who may call the leave routes
OWN_LEAVE = ("Doctor", "Receptionist", "Lab", "Pharmacist", "Billing")                  # whose own record carries leave: administrators have none
LEAVE_TABLES = {"Doctor": ("doctor_leave", "doctor_id")}                                  # everybody else: staff_leave
OTHER_LEAVE = ("staff_leave", "staff_id")
# job title shown in the pages -> (role name in table role, prefix of the staff code)
JOBS = {"Doctor": ("Doctor", "DOC"), "Pharmacist": ("Pharmacist", "PHM"), "Lab technician": ("Lab", "LAB"),
        "Receptionist": ("Receptionist", "REC"), "Billing staff": ("Billing", "BIL"), "Administrator": ("Admin", "ADM")}
COUNTERS = ("Counter 1", "Counter 2", "Counter 3")
SECTIONS = ("Blood tests", "Imaging", "Microbiology")
NAME_OK = re.compile(r"^[^\W\d_](?:[^\W\d_]|[ '.-]){0,59}$", re.UNICODE)
EMAIL_OK = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")
PHONE_OK = re.compile(r"^[0-9+()\- ]{7,20}$")
LICENCE_OK = re.compile(r"^[A-Za-z0-9-]{5,30}$")
TIME_OK = re.compile(r"^([01]\d|2[0-3]):(00|30)$")
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
OPEN_STATES = ("Booked", "Waiting", "In consultation")


# ------------------------------------------------------------------------------ reading
def _display(r):
    return ("Dr. " if r["job_title"] == "Doctor" else "") + r["first_name"] + " " + r["last_name"]


def _rows():
    return query(
        "SELECT s.staff_id, s.staff_code, s.user_id, s.job_title, s.phone, s.licence_no, "
        "(s.is_active AND u.is_active) AS active, d.name AS dept, u.first_name, u.last_name, u.email, "
        "doc.specialty, doc.room, doc.years_experience, ph.counter, lt.section "
        "FROM staff s JOIN user_account u ON u.user_id = s.user_id "
        "LEFT JOIN department d ON d.department_id = s.department_id "
        "LEFT JOIN doctor doc ON doc.staff_id = s.staff_id "
        "LEFT JOIN pharmacist ph ON ph.staff_id = s.staff_id "
        "LEFT JOIN lab_technician lt ON lt.staff_id = s.staff_id "
        "ORDER BY s.staff_code")


def _missing_table(e):
    """True for MySQL error 1146 (table does not exist): the migration was not run. Any other database error is a real error."""
    return bool(e.args) and e.args[0] == 1146


def _leave_table(job):
    return LEAVE_TABLES.get(job, OTHER_LEAVE)


def _leaves():
    """{staff_id: [leave, ...]} for leave that has not ended. Doctors come from doctor_leave, the rest from staff_leave."""
    out = {}
    for table, col in (LEAVE_TABLES["Doctor"], OTHER_LEAVE):
        try:
            rows = query("SELECT leave_id, %s AS sid, start_date, end_date, reason FROM %s WHERE end_date >= CURDATE() ORDER BY start_date" % (col, table))
        except ProgrammingError as e:
            if table == LEAVE_TABLES["Doctor"][0] or not _missing_table(e):
                raise
            rows = []                      # 21_staff_leave_all.sql was not run yet: the doctors still work
        for l in rows:
            out.setdefault(l["sid"], []).append({"id": l["leave_id"], "from": l["start_date"].isoformat(),
                                                 "to": l["end_date"].isoformat(), "reason": l["reason"] or ""})
    for lst in out.values():
        lst.sort(key=lambda x: (x["from"], x["to"]))
    return out


def _schedules():
    out = {}
    for s in query("SELECT doctor_id, weekday, CAST(start_time AS CHAR) AS st, CAST(end_time AS CHAR) AS en "
                   "FROM doctor_schedule ORDER BY doctor_id, weekday, start_time"):
        out.setdefault(s["doctor_id"], []).append({"day": s["weekday"], "start": s["st"][:5], "end": s["en"][:5]})
    return out


def _history():
    out = {}
    for a in query("SELECT a.record_id, a.details, a.created_at, CONCAT(u.first_name, ' ', u.last_name) AS who "
                   "FROM audit_log a LEFT JOIN user_account u ON u.user_id = a.user_id "
                   "WHERE a.action = 'STAFF_UPDATE' ORDER BY a.log_id DESC LIMIT 300"):
        try:
            changes = json.loads(a["details"] or "[]")
        except ValueError:
            changes = []
        lst = out.setdefault(a["record_id"], [])
        if len(lst) < 8:
            lst.append({"by": (a["who"] or "Unknown") + " (Administrator)", "at": a["created_at"].isoformat(timespec="seconds"), "changes": changes})
    return out


def _on_leave_today(leaves):
    today = date.today().isoformat()
    return bool(leaves) and any(l["from"] <= today <= l["to"] for l in leaves)


def _member(r, leaves, schedules, history):
    lv = leaves.get(r["staff_id"], [])
    return {"id": r["staff_code"], "name": _display(r), "first": r["first_name"], "last": r["last_name"], "role": r["job_title"],
            "on": bool(r["active"]), "email": r["email"] or "", "phone": r["phone"] or "", "dept": r["dept"] or "",
            "specialty": r["specialty"] or "", "licence": r["licence_no"] or "", "counter": r["counter"] or "", "section": r["section"] or "",
            "room": r["room"] or "", "years": r["years_experience"], "leave": lv, "leaveNow": _on_leave_today(lv),
            "schedule": schedules.get(r["staff_id"], []), "log": history.get(r["staff_code"], []),
            "updatedAt": (history.get(r["staff_code"]) or [{}])[0].get("at")}


def _public(r, leaves, schedules):
    return {"id": r["staff_code"], "name": _display(r), "role": "Doctor", "on": bool(r["active"]),
            # What the doctor cards and the booking pages need. Nothing private.
            "specialty": r["specialty"] or "", "room": r["room"] or "", "years": r["years_experience"],
            "schedule": schedules.get(r["staff_id"], []),
            "leaveNow": _on_leave_today(leaves.get(r["staff_id"], [])),
            # Only the dates, so the booking pages can grey out those days. The reason stays private.
            "leave": [{"from": l["from"], "to": l["to"]} for l in leaves.get(r["staff_id"], [])]}


def _answer(me, **extra):
    rows = _rows()
    leaves = _leaves()
    sch = _schedules()
    if me["role"] == "Admin":
        body = {"staff": [_member(r, leaves, sch, _history()) for r in rows], "departments": [d["name"] for d in query("SELECT name FROM department ORDER BY name")]}
    else:
        body = {"staff": [_public(r, leaves, sch) for r in rows if r["job_title"] == "Doctor"]}
    if me["role"] in OWN_LEAVE:                             # a staff member's own record, with their own leave
        mine = [r for r in rows if r["user_id"] == me["user_id"]]
        if mine:
            body["mine"] = _member(mine[0], leaves, sch, {})
    return jsonify(ok=True, **body, **extra)


def _fail(me, e):
    body = {"ok": False, "error": e.message}
    if e.errors:
        body["errors"] = e.errors
    if e.status in (404, 409) and me:
        return jsonify(body), e.status
    return jsonify(body), e.status


@bp.get("/api/staff")
def staff():
    me = _me()
    denied = _deny(me, EVERYONE)
    if denied:
        return denied
    return _answer(me)


# ------------------------------------------------------------------------------ validation
def _clean(body, creating, job):
    """Return (values, errors). Every field is checked again here, whatever the page already checked."""
    v, err = {}, {}
    name = re.sub(r"\s+", " ", re.sub(r"^\s*Dr\.?\s+", "", str(body.get("name") or ""), flags=re.I)).strip()
    parts = name.split(" ", 1)
    if len(parts) < 2 or not NAME_OK.match(parts[0]) or not NAME_OK.match(parts[1]):
        err["name"] = "Enter the first and the last name, using letters only."
    else:
        v["first"], v["last"] = parts
    email = str(body.get("email") or "").strip().lower()
    if creating or email:
        if not EMAIL_OK.match(email) or len(email) > 120:
            err["email"] = "Enter a full email address, like name@example.com."
        else:
            v["email"] = email
    elif not creating:
        err["email"] = "The email is their login, so it cannot be empty."
    phone = str(body.get("phone") or "").strip()
    if phone and not PHONE_OK.match(phone):
        err["phone"] = "Use 7 to 20 digits. Spaces, + and - are allowed."
    elif creating and not phone:
        err["phone"] = "Phone number is required."
    v["phone"] = phone or None
    v["dept"] = str(body.get("dept") or "").strip() or None
    licence = str(body.get("licence") or "").strip()
    if licence and not LICENCE_OK.match(licence):
        err["licence"] = "Use letters and numbers only, at least 5 characters."
    elif job in ("Doctor", "Pharmacist") and creating and not licence:
        err["licence"] = "Licence number is required."
    v["licence"] = licence or None
    if job == "Doctor":
        spec = re.sub(r"\s+", " ", str(body.get("specialty") or "")).strip()
        if len(spec) < 2 or len(spec) > 80:
            err["specialty"] = "Specialty is required (2 to 80 characters)."
        v["specialty"] = spec
        room = str(body.get("room") or "").strip()
        if len(room) > 20:
            err["room"] = "The room is too long (20 characters at most)."
        v["room"] = room or None
        yrs = str(body.get("years") if body.get("years") is not None else "").strip()
        if yrs and (not yrs.isdigit() or int(yrs) > 70):
            err["years"] = "Years of experience must be a whole number from 0 to 70."
        v["years"] = int(yrs) if yrs.isdigit() and int(yrs) <= 70 else None
    if job == "Pharmacist":
        c = str(body.get("counter") or "").strip()
        if c and c not in COUNTERS:
            err["counter"] = "Choose a counter from the list."
        v["counter"] = c or None
    if job == "Lab technician":
        s = str(body.get("section") or "").strip()
        if s and s not in SECTIONS:
            err["section"] = "Choose a section from the list."
        v["section"] = s or None
    return v, err


def _password_problem(pw):
    if len(pw) < 8:
        return "The password needs at least 8 characters."
    if len(pw.encode("utf-8")) > 72:
        return "The password is too long (72 bytes at most)."
    if not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        return "Use at least one letter and one number."
    return ""


def _hash(pw):
    return bcrypt.hashpw(pw.encode("utf-8"), bcrypt.gensalt(12)).decode("ascii")


def _dept_id(cur, name):
    if not name:
        return None
    cur.execute("SELECT department_id FROM department WHERE name = %s", (name,))
    row = cur.fetchone()
    if not row:
        raise Refuse("Choose a department from the list.", 400, {"dept": "Choose a department from the list."})
    return row["department_id"]


# ------------------------------------------------------------------------------ create
@bp.post("/api/staff")
def create():
    me = _me()
    denied = _deny(me, ADMIN)
    if denied:
        return denied
    body = request.get_json(silent=True) or {}
    job = str(body.get("role") or "")
    if job not in JOBS:
        return jsonify(ok=False, error="Please correct the highlighted fields.", errors={"role": "Choose a role."}), 400
    v, err = _clean(body, True, job)
    pw = str(body.get("password") or "")
    if _password_problem(pw):
        err["password"] = _password_problem(pw)
    if err:
        return jsonify(ok=False, error="Please correct the highlighted fields.", errors=err), 400
    role_name, prefix = JOBS[job]
    try:
        with _transaction() as cur:
            cur.execute("SELECT role_id FROM role WHERE name = %s", (role_name,))
            role = cur.fetchone()
            if not role:
                raise Refuse("The role does not exist in the database.", 400)
            cur.execute("SELECT 1 FROM user_account WHERE email = %s", (v["email"],))
            if cur.fetchone():
                raise Refuse("This email already has an account.", 409, {"email": "This email already has an account."})
            dept = _dept_id(cur, v["dept"])
            cur.execute("SELECT COALESCE(MAX(CAST(SUBSTRING(staff_code, 5) AS UNSIGNED)), 0) + 1 AS n FROM staff FOR UPDATE")
            code = "%s-%03d" % (prefix, cur.fetchone()["n"])
            cur.execute("INSERT INTO user_account (role_id, first_name, last_name, email, password_hash) VALUES (%s, %s, %s, %s, %s)",
                        (role["role_id"], v["first"], v["last"], v["email"], _hash(pw)))
            user_id = cur.lastrowid
            cur.execute("INSERT INTO staff (staff_code, user_id, department_id, job_title, phone, licence_no) VALUES (%s, %s, %s, %s, %s, %s)",
                        (code, user_id, dept, job, v["phone"], v["licence"]))
            staff_id = cur.lastrowid
            if job == "Doctor":
                cur.execute("INSERT INTO doctor (staff_id, specialty, room, years_experience) VALUES (%s, %s, %s, %s)",
                            (staff_id, v["specialty"], v["room"], v["years"]))
            elif job == "Pharmacist":
                cur.execute("INSERT INTO pharmacist (staff_id, counter) VALUES (%s, %s)", (staff_id, v["counter"]))
            elif job == "Lab technician":
                cur.execute("INSERT INTO lab_technician (staff_id, section) VALUES (%s, %s)", (staff_id, v["section"]))
            _log(cur, me["user_id"], "STAFF_CREATE", "staff", code, "%s %s" % (job, v["email"]))
    except Refuse as e:
        return _fail(me, e)
    except IntegrityError:
        return jsonify(ok=False, error="This email already has an account.", errors={"email": "This email already has an account."}), 409
    return _answer(me, id=code, message="%s %s was added with ID %s." % (v["first"], v["last"], code))


# ------------------------------------------------------------------------------ edit
def _lock_staff(cur, code):
    cur.execute("SELECT s.staff_id, s.staff_code, s.user_id, s.job_title, s.phone, s.licence_no, s.department_id, "
                "(s.is_active AND u.is_active) AS active, u.first_name, u.last_name, u.email, d.name AS dept "
                "FROM staff s JOIN user_account u ON u.user_id = s.user_id LEFT JOIN department d ON d.department_id = s.department_id "
                "WHERE s.staff_code = %s FOR UPDATE", (code,))
    row = cur.fetchone()
    if not row:
        raise Refuse("This staff member no longer exists.", 404)
    return row


def _extra(cur, row):
    job, sid = row["job_title"], row["staff_id"]
    if job == "Doctor":
        cur.execute("SELECT specialty, room, years_experience AS years FROM doctor WHERE staff_id = %s", (sid,))
    elif job == "Pharmacist":
        cur.execute("SELECT counter FROM pharmacist WHERE staff_id = %s", (sid,))
    elif job == "Lab technician":
        cur.execute("SELECT section FROM lab_technician WHERE staff_id = %s", (sid,))
    else:
        return {}
    return cur.fetchone() or {}


@bp.put("/api/staff/<code>")
def update(code):
    me = _me()
    denied = _deny(me, ADMIN)
    if denied:
        return denied
    body = request.get_json(silent=True) or {}
    status = str(body.get("status") or "")
    if status not in ("Active", "Inactive"):
        return jsonify(ok=False, error="Please correct the highlighted fields.", errors={"status": "Choose Active or Inactive."}), 400
    try:
        with _transaction() as cur:
            row = _lock_staff(cur, code)
            job = row["job_title"]
            v, err = _clean(body, False, job)
            if err:
                raise Refuse("Please correct the highlighted fields.", 400, err)
            want_active = status == "Active"
            if not want_active and row["active"]:
                if row["user_id"] == me["user_id"]:
                    raise Refuse("You cannot deactivate your own account.", 400, {"status": "You cannot deactivate your own account."})
                if job == "Administrator":
                    cur.execute("SELECT COUNT(*) AS n FROM staff s JOIN user_account u ON u.user_id = s.user_id "
                                "WHERE s.job_title = 'Administrator' AND s.is_active AND u.is_active AND s.staff_id <> %s", (row["staff_id"],))
                    if cur.fetchone()["n"] == 0:
                        raise Refuse("This is the last active administrator, so it cannot be deactivated.", 409, {"status": "The last administrator cannot be deactivated."})
                if job == "Doctor":
                    cur.execute("SELECT COUNT(*) AS n FROM appointment WHERE doctor_id = %s AND appointment_date >= CURDATE() "
                                "AND status IN ('Booked', 'Waiting', 'In consultation')", (row["staff_id"],))
                    n = cur.fetchone()["n"]
                    if n:
                        raise Refuse("This doctor still has %d open visit(s) from today on. Cancel or move them first." % n, 409)
            if v.get("email") and v["email"] != (row["email"] or ""):
                cur.execute("SELECT 1 FROM user_account WHERE email = %s AND user_id <> %s", (v["email"], row["user_id"]))
                if cur.fetchone():
                    raise Refuse("This email already has an account.", 409, {"email": "This email already has an account."})
            dept = _dept_id(cur, v["dept"])
            old = _extra(cur, row)
            # what changed, for the change history (the server writes it, not the page)
            new_vals = {"Full name": ("%s %s" % (v["first"], v["last"]), "%s %s" % (row["first_name"], row["last_name"])),
                        "Email": (v["email"], row["email"] or ""), "Phone number": (v["phone"] or "", row["phone"] or ""),
                        "Department": (v["dept"] or "", row["dept"] or ""), "Licence number": (v["licence"] or "", row["licence_no"] or ""),
                        "Account status": ("Active" if want_active else "Inactive", "Active" if row["active"] else "Inactive")}
            if job == "Doctor":
                new_vals.update({"Specialty": (v["specialty"], old.get("specialty") or ""), "Room": (v["room"] or "", old.get("room") or ""),
                                 "Years of experience": (str(v["years"] if v["years"] is not None else ""),
                                                         str(old.get("years") if old.get("years") is not None else ""))})
            if job == "Pharmacist":
                new_vals["Pharmacy counter"] = (v["counter"] or "", old.get("counter") or "")
            if job == "Lab technician":
                new_vals["Lab section"] = (v["section"] or "", old.get("section") or "")
            changes = [{"label": k, "from": b, "to": a} for k, (a, b) in new_vals.items() if a != b]
            cur.execute("UPDATE user_account SET first_name = %s, last_name = %s, email = %s, is_active = %s WHERE user_id = %s",
                        (v["first"], v["last"], v.get("email") or row["email"], want_active, row["user_id"]))
            cur.execute("UPDATE staff SET phone = %s, department_id = %s, licence_no = %s, is_active = %s WHERE staff_id = %s",
                        (v["phone"], dept, v["licence"], want_active, row["staff_id"]))
            if job == "Doctor":
                cur.execute("UPDATE doctor SET specialty = %s, room = %s, years_experience = %s WHERE staff_id = %s",
                            (v["specialty"], v["room"], v["years"], row["staff_id"]))
            elif job == "Pharmacist":
                cur.execute("UPDATE pharmacist SET counter = %s WHERE staff_id = %s", (v["counter"], row["staff_id"]))
            elif job == "Lab technician":
                cur.execute("UPDATE lab_technician SET section = %s WHERE staff_id = %s", (v["section"], row["staff_id"]))
            if changes:
                _log(cur, me["user_id"], "STAFF_UPDATE", "staff", code, json.dumps(changes, ensure_ascii=False)[:4000])
    except Refuse as e:
        return _fail(me, e)
    except IntegrityError:
        return jsonify(ok=False, error="This email already has an account.", errors={"email": "This email already has an account."}), 409
    return _answer(me, changed=len(changes))


@bp.post("/api/staff/<code>/password")
def password(code):
    me = _me()
    denied = _deny(me, ADMIN)
    if denied:
        return denied
    pw = str((request.get_json(silent=True) or {}).get("password") or "")
    problem = _password_problem(pw)
    if problem:
        return jsonify(ok=False, error=problem, errors={"password": problem}), 400
    try:
        with _transaction() as cur:
            row = _lock_staff(cur, code)
            cur.execute("UPDATE user_account SET password_hash = %s WHERE user_id = %s", (_hash(pw), row["user_id"]))
            _log(cur, me["user_id"], "STAFF_PASSWORD", "staff", code, "password was reset")
    except Refuse as e:
        return _fail(me, e)
    return _answer(me, message="A new password was set. Tell the staff member in person, and ask them not to share it.")


# ------------------------------------------------------------------------------ schedule
def _minutes(t):
    return int(t[:2]) * 60 + int(t[3:])


@bp.put("/api/staff/<code>/schedule")
def schedule(code):
    me = _me()
    denied = _deny(me, ADMIN)
    if denied:
        return denied
    raw = (request.get_json(silent=True) or {}).get("blocks")
    if not isinstance(raw, list) or len(raw) > 21:
        return jsonify(ok=False, error="The working hours are not valid."), 400
    blocks = []
    for b in raw:
        b = b if isinstance(b, dict) else {}
        try:
            day = int(b.get("day"))
        except (TypeError, ValueError):
            day = 0
        st, en = str(b.get("start") or ""), str(b.get("end") or "")
        if not 1 <= day <= 7 or not TIME_OK.match(st) or not TIME_OK.match(en):
            return jsonify(ok=False, error="Use times on the hour or half hour, for example 09:00."), 400
        if _minutes(en) <= _minutes(st):
            return jsonify(ok=False, error="%s: the end must be after the start." % DAYS[day - 1]), 400
        blocks.append((day, st, en))
    blocks.sort()
    for a, b in zip(blocks, blocks[1:]):
        if a[0] == b[0] and _minutes(b[1]) < _minutes(a[2]):
            return jsonify(ok=False, error="%s: two time blocks overlap." % DAYS[a[0] - 1]), 400
    try:
        with _transaction() as cur:
            row = _lock_staff(cur, code)
            if row["job_title"] != "Doctor":
                raise Refuse("Only doctors have working hours.", 400)
            cur.execute("DELETE FROM doctor_schedule WHERE doctor_id = %s", (row["staff_id"],))
            if blocks:
                cur.executemany("INSERT INTO doctor_schedule (doctor_id, weekday, start_time, end_time) VALUES (%s, %s, %s, %s)",
                                [(row["staff_id"],) + b for b in blocks])
            # visits that are already booked and now fall outside the working hours: report them, do not delete them
            cur.execute("SELECT appointment_date, CAST(appointment_time AS CHAR) AS t FROM appointment "
                        "WHERE doctor_id = %s AND appointment_date >= CURDATE() AND status IN ('Booked', 'Waiting')", (row["staff_id"],))
            outside = 0
            for a in cur.fetchall():
                wd, m = a["appointment_date"].isoweekday(), _minutes(a["t"][:5])
                if not any(b[0] == wd and _minutes(b[1]) <= m < _minutes(b[2]) for b in blocks):
                    outside += 1
            _log(cur, me["user_id"], "STAFF_SCHEDULE", "staff", code, "%d block(s)" % len(blocks))
    except Refuse as e:
        return _fail(me, e)
    msg = "The working hours were saved."
    if outside:
        msg += " %d booked visit(s) fall outside these hours: reception should move them." % outside
    return _answer(me, message=msg, outside=outside)


# ------------------------------------------------------------------------------ leave
def _leave_target(cur, me, code):
    row = _lock_staff(cur, code)
    if row["job_title"] == "Administrator":
        raise Refuse("Administrators do not have leave.", 400)
    if me["role"] != "Admin" and row["user_id"] != me["user_id"]:
        raise Refuse("This staff member no longer exists.", 404)
    return row


def _tell_admins(cur, me, row, code, text):
    """The bell of every administrator, when somebody else changes their own leave. The reason is never put in it."""
    if me["role"] == "Admin":
        return
    who = "%s %s (%s)" % (row["first_name"], row["last_name"], row["job_title"])
    notify_role(cur, "Admin", "staff_leave", "%s %s" % (who, text), "staff.html")


def _no_table():
    return jsonify(ok=False, error="Leave for this kind of staff is not set up yet. Ask the administrator to run database/21_staff_leave_all.sql."), 503


@bp.post("/api/staff/<code>/leave")
def add_leave(code):
    me = _me()
    denied = _deny(me, LEAVE_ROLES)
    if denied:
        return denied
    b = request.get_json(silent=True) or {}
    try:
        start, end = date.fromisoformat(str(b.get("from") or "")), date.fromisoformat(str(b.get("to") or ""))
    except ValueError:
        return jsonify(ok=False, error="Choose the first and the last day of the leave.", errors={"from": "Choose the dates."}), 400
    reason = re.sub(r"\s+", " ", str(b.get("reason") or "")).strip()
    errors = {}
    if start < date.today():
        errors["from"] = "The leave cannot start in the past."
    if end < start:
        errors["to"] = "The last day cannot be before the first day."
    elif (end - start).days > 365:
        errors["to"] = "Leave can be one year at most."
    if len(reason) > 120:
        errors["reason"] = "The reason is too long (120 characters at most)."
    if errors:
        return jsonify(ok=False, error="Please correct the highlighted fields.", errors=errors), 400
    try:
        with _transaction() as cur:
            row = _leave_target(cur, me, code)
            table, col = _leave_table(row["job_title"])
            cur.execute("SELECT 1 FROM %s WHERE %s = %%s AND start_date <= %%s AND end_date >= %%s" % (table, col), (row["staff_id"], end, start))
            if cur.fetchone():
                raise Refuse("This overlaps leave that is already saved.", 409)
            if row["job_title"] == "Doctor":              # only a doctor has booked visits that the leave would break
                cur.execute("SELECT COUNT(*) AS n FROM appointment WHERE doctor_id = %s AND appointment_date BETWEEN %s AND %s "
                            "AND status IN ('Booked', 'Waiting', 'In consultation')", (row["staff_id"], start, end))
                n = cur.fetchone()["n"]
                if n:
                    raise Refuse("%d visit(s) are booked in these dates. Reception must cancel or move them first." % n, 409)
            cur.execute("INSERT INTO %s (%s, start_date, end_date, reason, created_by) VALUES (%%s, %%s, %%s, %%s, %%s)" % (table, col),
                        (row["staff_id"], start, end, reason or None, me["user_id"]))
            _log(cur, me["user_id"], "LEAVE_ADD", "staff", code, "%s to %s" % (start, end))
            _tell_admins(cur, me, row, code, "will be away from %s to %s." % (start, end))
    except Refuse as e:
        return _fail(me, e)
    except ProgrammingError as e:
        if not _missing_table(e):
            raise
        return _no_table()
    msg = "The leave was saved."
    if row["job_title"] == "Doctor":
        msg += " The doctor cannot be booked on those days."
    return _answer(me, message=msg)


@bp.delete("/api/staff/<code>/leave/<int:leave_id>")
def remove_leave(code, leave_id):
    me = _me()
    denied = _deny(me, LEAVE_ROLES)
    if denied:
        return denied
    try:
        with _transaction() as cur:
            row = _leave_target(cur, me, code)
            table, col = _leave_table(row["job_title"])
            cur.execute("DELETE FROM %s WHERE leave_id = %%s AND %s = %%s" % (table, col), (leave_id, row["staff_id"]))
            if cur.rowcount == 0:
                raise Refuse("This leave was already removed.", 404)
            _log(cur, me["user_id"], "LEAVE_REMOVE", "staff", code, str(leave_id))
            _tell_admins(cur, me, row, code, "cancelled a planned leave.")
    except Refuse as e:
        return _fail(me, e)
    except ProgrammingError as e:
        if not _missing_table(e):
            raise
        return _no_table()
    return _answer(me, message="The leave was removed.")
