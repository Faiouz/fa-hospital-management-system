"""Patient records in the database.

    GET    /api/patients/records       the list the Patients, doctor, reception, billing... pages use
    POST   /api/patients               register a new patient            (Admin, Receptionist)
    PUT    /api/patients/<code>        change a patient's details        (Admin, Receptionist)
    DELETE /api/patients/<code>        remove a patient (only if nothing depends on it)  (Admin)

Every route checks the role of the person who is logged in, on the server.
"""
import json
import re
from datetime import date, datetime

import pymysql
from flask import Blueprint, jsonify, request, session

from db import get_connection, query

bp = Blueprint("patient_routes", __name__)

FULL_ROLES = ("Admin", "Doctor", "Receptionist")       # may see the whole record (a Doctor only for their own patients)
BASIC_ROLES = ("Billing", "Lab", "Pharmacist")         # only need to find a patient: ID, name, phone, status
WRITE_ROLES = ("Admin", "Receptionist")
STATUSES = ("New", "Active", "Follow-up", "Inactive")
BLOOD = ("A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-")
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$")
NOT_STATED = "Not stated"      # what the database keeps when a relationship is empty


# ---------------------------------------------------------------- who is asking
def _me():
    uid = session.get("user_id")
    if not uid:
        return None
    rows = query(
        "SELECT u.user_id, u.first_name, u.last_name, r.name AS role FROM user_account u "
        "JOIN role r ON r.role_id = u.role_id WHERE u.user_id = %s AND u.is_active", (uid,))
    return rows[0] if rows else None


# A doctor's own patients = patients who have (or had) a visit booked with that doctor. Cancelled visits do not count.
MY_PATIENTS = ("SELECT a.patient_id FROM appointment a JOIN staff s ON s.staff_id = a.doctor_id "
               "WHERE s.user_id = %s AND a.status <> 'Cancelled'")


def is_my_patient(doctor_user_id, patient_code):
    """True if this doctor has a visit with this patient (used by the other route files too)."""
    return bool(query("SELECT 1 FROM patient p WHERE p.patient_code = %s AND p.patient_id IN (" + MY_PATIENTS + ") LIMIT 1",
                      (patient_code, doctor_user_id)))


def _deny(me, roles):
    if not me:
        return jsonify(ok=False, error="Please log in again."), 401
    if me["role"] not in roles:
        return jsonify(ok=False, error="Your role is not allowed to do this."), 403
    return None


# ---------------------------------------------------------------- checks (same rules as the pages)
def _digits(v):
    return re.sub(r"\D", "", v or "")


def _name_error(v, label="Name", full=True):
    v = re.sub(r"\s+", " ", (v or "").strip())
    if not v:
        return label + " is required."
    if re.search(r"\d", v):
        return label + " cannot contain numbers."
    if not (v[0].isalpha() and all(ch.isalpha() or ch in " '’.-" for ch in v)):
        return label + " can only contain letters, spaces, hyphens and apostrophes."
    if sum(ch.isalpha() for ch in v) < 2:
        return label + " is too short."
    if len(v) > 120:
        return label + " is too long."
    if full and len(v.split(" ")) < 2:
        return "Enter the first and last name."
    return ""


def _phone_error(v, label="Phone number"):
    v = (v or "").strip()
    if not v:
        return label + " is required."
    if re.search(r"[^\d\s+\-()]", v):
        return label + " can only contain digits, spaces, + and -."
    if "+" in v[1:]:
        return "The + sign can only be at the start."
    d = _digits(v)
    if len(d) < 7 or len(d) > 15:
        return label + " must have 7 to 15 digits."
    if len(set(d)) == 1:
        return label + " cannot be the same digit repeated (like 0000000)."
    if d in "01234567890123456789" or d in "98765432109876543210":
        return label + " cannot be a sequence like 1234567."
    return ""


def _age(d):
    t = date.today()
    return t.year - d.year - ((t.month, t.day) < (d.month, d.day))


def _parse_dob(v):
    try:
        d = date.fromisoformat(str(v or ""))
    except ValueError:
        return None, "Enter a complete date of birth (day, month and year)."
    if d.year < 1900:
        return None, "Enter a realistic date of birth."
    if d > date.today():
        return None, "Date of birth cannot be in the future."
    return d, ""


def _check(upd, can_set_status):
    """Check the fields that were sent. Returns (errors, clean) where clean holds database-ready values."""
    err, clean = {}, {}
    s = lambda k: (upd.get(k) if isinstance(upd.get(k), str) else "").strip()

    if "name" in upd:
        e = _name_error(s("name"), "Name")
        if e: err["name"] = e
        else: clean["name"] = re.sub(r"\s+", " ", s("name"))
    if "phone" in upd:
        e = _phone_error(s("phone"))
        if e: err["phone"] = e
        else: clean["phone"] = s("phone")
    if "dob" in upd:
        d, e = _parse_dob(s("dob"))
        if e: err["dob"] = e
        else: clean["dob"] = d
    if "gender" in upd:
        if s("gender") not in ("", "Female", "Male", "Other"): err["gender"] = "Choose a gender from the list."
        else: clean["gender"] = s("gender") or None
    if "bloodGroup" in upd:
        if s("bloodGroup") not in ("",) + BLOOD: err["bloodGroup"] = "Choose a blood group from the list."
        else: clean["bloodGroup"] = s("bloodGroup") or None
    if "email" in upd:
        if s("email") and (not EMAIL_RE.match(s("email")) or len(s("email")) > 120): err["email"] = "Enter a valid email, like name@mail.com."
        else: clean["email"] = s("email") or None
    if "address" in upd:
        if len(s("address")) > 200: err["address"] = "The address is too long."
        else: clean["address"] = s("address") or None
    if "guardian" in upd:
        if s("guardian") and _name_error(s("guardian"), "Guardian name", full=False): err["guardian"] = _name_error(s("guardian"), "Guardian name", full=False)
        else: clean["guardian"] = re.sub(r"\s+", " ", s("guardian")) or None
    if "emName" in upd:
        if s("emName") and _name_error(s("emName"), "Emergency contact", full=False): err["emName"] = _name_error(s("emName"), "Emergency contact", full=False)
        else: clean["emName"] = re.sub(r"\s+", " ", s("emName"))
    if "emRelation" in upd:
        if len(s("emRelation")) > 40: err["emRelation"] = "The relationship is too long."
        else: clean["emRelation"] = s("emRelation")
    if "emPhone" in upd:
        if s("emPhone") and _phone_error(s("emPhone"), "Emergency phone"): err["emPhone"] = _phone_error(s("emPhone"), "Emergency phone")
        else: clean["emPhone"] = s("emPhone")
    if "allergies" in upd:
        items, seen = [], set()
        raw = upd.get("allergies")
        if not isinstance(raw, list) or len(raw) > 30:
            err["allergies"] = "The allergy list is not valid."
        else:
            for a in raw:
                a = re.sub(r"\s+", " ", a.strip()) if isinstance(a, str) else ""
                if not a or len(a) > 40 or not re.match(r"^[^\W_][\w\s'.,()/-]*$", a, re.U):
                    err["allergies"] = "Each allergy needs letters or numbers and fewer than 40 characters."
                    break
                if a.lower() not in seen:
                    seen.add(a.lower()); items.append(a)
            else:
                clean["allergies"] = items
    if "noAllergies" in upd:
        clean["noAllergies"] = bool(upd.get("noAllergies"))
    if "status" in upd:
        if not can_set_status: err["status"] = "Only an administrator can change the status."
        elif upd.get("status") not in STATUSES: err["status"] = "Choose a status from the list."
        else: clean["status"] = upd.get("status")
    return err, clean


# ---------------------------------------------------------------- building records for the pages
def _records(full, only_code=None, doctor_user_id=None):
    where, args = ("WHERE patient_code = %s", (only_code,)) if only_code else ("", ())
    if doctor_user_id is not None:            # a doctor only receives their own patients
        where += (" AND " if where else "WHERE ") + "patient_id IN (" + MY_PATIENTS + ")"
        args = tuple(args) + (doctor_user_id,)
    pats = query("SELECT * FROM patient " + where + " ORDER BY patient_code", args)
    if not full:
        return [{"id": p["patient_code"], "name": p["full_name"], "phone": p["phone"], "status": p["status"], "_d": 1} for p in pats]

    ids = {p["patient_id"]: p["patient_code"] for p in pats}
    contacts, allergies, logs = {}, {}, {}
    for c in query("SELECT patient_id, name, relationship, phone FROM emergency_contact ORDER BY contact_id"):
        contacts.setdefault(c["patient_id"], c)               # the first contact is the one the pages show
    for a in query("SELECT patient_id, substance FROM allergy ORDER BY allergy_id"):
        allergies.setdefault(a["patient_id"], []).append(a["substance"])
    for l in query("SELECT record_id, details FROM audit_log WHERE action = 'PATIENT_UPDATE' ORDER BY log_id DESC LIMIT 2000"):
        try:
            logs.setdefault(l["record_id"], []).append(json.loads(l["details"]))
        except (TypeError, ValueError):
            pass

    out = []
    for p in pats:
        c = contacts.get(p["patient_id"]) or {}
        log = logs.get(p["patient_code"], [])[:30]
        rel = c.get("relationship") or ""
        out.append({
            "id": p["patient_code"], "name": p["full_name"], "phone": p["phone"], "status": p["status"],
            "dob": p["date_of_birth"].isoformat(), "gender": p["gender"] or "", "bloodGroup": p["blood_group"] or "",
            "email": p["email"] or "", "address": p["address"] or "", "guardian": p["guardian_name"] or "",
            "emName": c.get("name") or "", "emRelation": "" if rel == NOT_STATED else rel, "emPhone": c.get("phone") or "",
            "allergies": allergies.get(p["patient_id"], []), "noAllergies": bool(p["no_known_allergies"]),
            "log": log, "updatedAt": log[0]["at"] if log else None, "updatedBy": log[0]["by"] if log else None, "_d": 1,
        })
    return out


def _log(cur, user_id, action, code, details):
    cur.execute("INSERT INTO audit_log (user_id, action, table_name, record_id, details) VALUES (%s, %s, 'patient', %s, %s)",
                (user_id, action, code, details if isinstance(details, str) else json.dumps(details, ensure_ascii=False)))


def _next_code(cur):
    year = datetime.now().year
    cur.execute("SELECT COALESCE(MAX(CAST(SUBSTRING_INDEX(patient_code, '-', -1) AS UNSIGNED)), 0) + 1 AS n "
                "FROM patient WHERE patient_code LIKE %s", ("PT-%d-%%" % year,))
    return "PT-%d-%04d" % (year, cur.fetchone()["n"])


def _save_contact_and_allergies(cur, patient_id, clean):
    """Emergency contact (the one the pages show) and the allergy list."""
    if any(k in clean for k in ("emName", "emRelation", "emPhone")):
        cur.execute("SELECT contact_id, name, relationship, phone FROM emergency_contact WHERE patient_id = %s ORDER BY contact_id LIMIT 1", (patient_id,))
        old = cur.fetchone() or {}
        name = clean.get("emName", old.get("name") or "")
        rel = clean.get("emRelation", "" if old.get("relationship") in (None, NOT_STATED) else old.get("relationship"))
        phone = clean.get("emPhone", old.get("phone") or "")
        if not (name or phone):
            if old: cur.execute("DELETE FROM emergency_contact WHERE contact_id = %s", (old["contact_id"],))
        elif old:
            cur.execute("UPDATE emergency_contact SET name = %s, relationship = %s, phone = %s WHERE contact_id = %s",
                        (name or "Not stated", rel or NOT_STATED, phone or None, old["contact_id"]))
        else:
            cur.execute("INSERT INTO emergency_contact (patient_id, name, relationship, phone) VALUES (%s, %s, %s, %s)",
                        (patient_id, name or "Not stated", rel or NOT_STATED, phone or None))
    if "allergies" in clean:
        cur.execute("DELETE FROM allergy WHERE patient_id = %s", (patient_id,))
        for a in clean["allergies"]:
            cur.execute("INSERT INTO allergy (patient_id, substance) VALUES (%s, %s)", (patient_id, a))


# ---------------------------------------------------------------- routes
@bp.get("/api/patients/records")
def list_records():
    me = _me()
    denied = _deny(me, FULL_ROLES + BASIC_ROLES)
    if denied:
        return denied
    doctor = me["user_id"] if me["role"] == "Doctor" else None
    return jsonify(ok=True, patients=_records(full=me["role"] in FULL_ROLES, doctor_user_id=doctor))


@bp.post("/api/patients")
def create():
    me = _me()
    denied = _deny(me, WRITE_ROLES)
    if denied:
        return denied
    body = request.get_json(silent=True) or {}
    rec, force = body.get("record") or {}, bool(body.get("force"))

    err, clean = _check(rec, can_set_status=False)
    for k in ("name", "phone", "dob"):
        if k not in rec and k not in err:
            err[k] = "This field is required."
    if not err and _age(clean["dob"]) < 18 and not clean.get("guardian"):
        err["guardian"] = "Enter the name of the parent or guardian."
    if err:
        return jsonify(ok=False, errors=err, error="Please correct the highlighted fields."), 400

    if not force and query("SELECT 1 FROM patient WHERE LOWER(full_name) = LOWER(%s) AND date_of_birth = %s", (clean["name"], clean["dob"])):
        return jsonify(ok=False, duplicate=True, error="A patient with this name and date of birth is already registered."), 409

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            for _ in range(5):                      # retry if two receptionists register at the same moment
                code = _next_code(cur)
                try:
                    cur.execute(
                        "INSERT INTO patient (patient_code, full_name, date_of_birth, phone, guardian_name, status) VALUES (%s, %s, %s, %s, %s, 'New')",
                        (code, clean["name"], clean["dob"], clean["phone"], clean.get("guardian")))
                    break
                except pymysql.err.IntegrityError as e:
                    if "uq_patient_code" not in str(e):
                        raise
            else:
                raise RuntimeError("Could not create a patient number.")
            pid = cur.lastrowid
            _save_contact_and_allergies(cur, pid, {k: clean[k] for k in ("emName", "emPhone") if clean.get(k)})
            _log(cur, me["user_id"], "PATIENT_CREATE", code, clean["name"])
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return jsonify(ok=True, patient=_records(True, code)[0]), 201


@bp.put("/api/patients/<code>")
def update(code):
    me = _me()
    denied = _deny(me, WRITE_ROLES)
    if denied:
        return denied
    body = request.get_json(silent=True) or {}
    upd = body.get("upd") or {}
    err, clean = _check(upd, can_set_status=(me["role"] == "Admin"))
    if err:
        return jsonify(ok=False, errors=err, error=next(iter(err.values()))), 400

    rows = query("SELECT patient_id FROM patient WHERE patient_code = %s", (code,))
    if not rows:
        return jsonify(ok=False, error="This patient no longer exists."), 404
    pid = rows[0]["patient_id"]

    columns = {"name": "full_name", "phone": "phone", "dob": "date_of_birth", "gender": "gender", "bloodGroup": "blood_group",
               "email": "email", "address": "address", "guardian": "guardian_name", "status": "status"}
    sets = [(columns[k], clean[k]) for k in columns if k in clean]
    if "noAllergies" in clean:
        sets.append(("no_known_allergies", clean["noAllergies"]))

    changes = []
    for c in (body.get("changes") or [])[:40]:
        if isinstance(c, dict):
            changes.append({k: str(c.get(k, ""))[:200] for k in ("label", "from", "to")})

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            if sets:
                cur.execute("UPDATE patient SET " + ", ".join(c + " = %s" for c, _ in sets) + " WHERE patient_id = %s",
                            [v for _, v in sets] + [pid])
            _save_contact_and_allergies(cur, pid, clean)
            if changes:
                by = "%s %s (%s)" % (me["first_name"], me["last_name"], "Administrator" if me["role"] == "Admin" else me["role"])
                _log(cur, me["user_id"], "PATIENT_UPDATE", code,
                     {"at": datetime.utcnow().isoformat(timespec="seconds") + "Z", "by": by, "changes": changes})
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return jsonify(ok=True, patient=_records(True, code)[0])


@bp.delete("/api/patients/<code>")
def remove(code):
    me = _me()
    denied = _deny(me, ("Admin",))
    if denied:
        return denied
    rows = query("SELECT patient_id, user_id, full_name FROM patient WHERE patient_code = %s", (code,))
    if not rows:
        return jsonify(ok=False, error="This patient no longer exists."), 404
    p = rows[0]
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM patient WHERE patient_id = %s", (p["patient_id"],))
            if p["user_id"]:
                cur.execute("UPDATE user_account SET is_active = FALSE WHERE user_id = %s", (p["user_id"],))
            _log(cur, me["user_id"], "PATIENT_DELETE", code, p["full_name"])
        conn.commit()
    except pymysql.err.IntegrityError:
        conn.rollback()
        return jsonify(ok=False, error=p["full_name"] + " has visits, lab, pharmacy or billing records, so the record cannot be removed. Deactivate the patient instead."), 409
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return jsonify(ok=True)
