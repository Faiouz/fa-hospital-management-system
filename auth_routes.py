"""Login that checks the database (table user_account).

Routes
    POST /api/signup   {role, first, last, email, phone, gender, dob, password, emergency_name, emergency_phone}
    POST /api/login    {identifier, password}  -> {ok, user}
    GET  /api/me                               -> the account that is signed in on the server
    POST /api/logout

Needs:  pip install bcrypt
"""
import os
import re
import secrets
from datetime import date, datetime

import bcrypt
import pymysql
from flask import Blueprint, jsonify, request, session

from db import execute, get_connection, query
from ratelimit import clear, client_ip, count, hit

bp = Blueprint("auth_routes", __name__)

# Login tries are counted in the database (ratelimit.py). Three limits, in the last WINDOW_MIN minutes:
MAX_FAILS = 5          # wrong passwords for ONE account from ONE computer (so a stranger cannot lock you out from far away)
IP_MAX_FAILS = 20      # wrong passwords from ONE computer, whatever the account (stops "try one password on everyone")
ACCOUNT_MAX_FAILS = 30 # wrong passwords for ONE account from ALL computers together (stops a team of computers)
WINDOW_MIN = 10

SIGNUP_MAX = 5         # new accounts allowed from one address ...
SIGNUP_HOURS = 1       # ... in this many hours

# Used so that an unknown account takes as long to refuse as a known one.
_DUMMY_HASH = bcrypt.hashpw(b"not-a-real-password", bcrypt.gensalt(10))


@bp.record_once
def _set_secret_key(state):
    """Flask needs a secret key to sign the login cookie. Set FA_SECRET_KEY to keep
    sessions after a restart; otherwise a new random key is made every time main.py starts."""
    if not state.app.secret_key:
        state.app.secret_key = os.environ.get("FA_SECRET_KEY") or secrets.token_hex(32)
    state.app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    state.app.config["SESSION_COOKIE_HTTPONLY"] = True


def _clean_phone(p):
    return re.sub(r"[^\d+]", "", p or "")


def _public(row):
    """What the browser is allowed to know about the account (never the hash)."""
    email = row["email"] or ""
    # Keep the same ids the prototype already used for the demo staff, so saved doctor
    # profiles in the browser still match. Other accounts get db-<number>.
    if email.endswith("@fahospital.example"):
        uid = "demo-" + email.split("@")[0]
    else:
        uid = "db-%s" % row["user_id"]
    return {
        "id": uid,
        "role": row["role"],
        "first": row["first_name"],
        "last": row["last_name"],
        "email": email,
        "phone": row["phone"] or "",
    }


def _log(user_id, action, details=None):
    try:
        execute(
            "INSERT INTO audit_log (user_id, action, table_name, details) VALUES (%s, %s, 'user_account', %s)",
            (user_id, action, (details or "")[:250] or None),
        )
    except Exception:
        pass    # a logging problem must never block a login


def _check(password, stored_hash):
    try:
        return bcrypt.checkpw(password.encode("utf-8")[:72], stored_hash.encode("utf-8"))
    except ValueError:
        return False


# ----------------------------------------------------------------------------------------------
# SIGN UP  (creates a user_account and, for patients, a patient record + emergency contact)
# The browser already checks these fields, but the server checks them again: never trust the browser.
# ----------------------------------------------------------------------------------------------
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$")
SELF_SERVICE_ROLES = ("Patient", "Visitor")      # staff accounts are NEVER created from this page


def _name_ok(v):
    v = (v or "").strip()
    return len(v) >= 2 and len(v) <= 60 and v[0].isalpha() and all(ch.isalpha() or ch in " '’-" for ch in v)


def _phone_error(raw):
    p = _clean_phone(raw)
    if not re.fullmatch(r"\+?\d{7,15}", p):
        return "Enter 7 to 15 digits. Letters are not allowed."
    d = re.sub(r"\D", "", p)
    if len(set(d)) == 1:
        return "The same digit repeated is not a real number."
    if d in "01234567890123456789" or d in "98765432109876543210":
        return "A sequence like 1234567 is not a real number."
    return ""


def _age(d):
    t = date.today()
    return t.year - d.year - ((t.month, t.day) < (d.month, d.day))


def _validate_signup(data):
    err = {}
    role = data.get("role")
    if role not in SELF_SERVICE_ROLES:
        err["role"] = "Choose Patient or Visitor."
    first = (data.get("first") or "").strip()
    last = (data.get("last") or "").strip()
    email = (data.get("email") or "").strip().lower()
    phone = _clean_phone(data.get("phone"))
    password = data.get("password") or ""
    if not _name_ok(first):
        err["first"] = "Use letters only (at least 2)."
    if not _name_ok(last):
        err["last"] = "Use letters only (at least 2)."
    if not EMAIL_RE.match(email) or len(email) > 120:
        err["email"] = "Enter a valid email, like name@mail.com."
    if _phone_error(data.get("phone")):
        err["phone"] = _phone_error(data.get("phone"))
    if data.get("gender") not in ("Female", "Male"):
        err["gender"] = "Please choose one."
    dob = None
    try:
        dob = date.fromisoformat(str(data.get("dob") or ""))
    except ValueError:
        err["dob"] = "Enter a complete date of birth."
    if dob:
        if dob > date.today() or dob < date(1900, 1, 1):
            err["dob"] = "Enter a realistic date of birth."
        elif _age(dob) < 18:
            err["dob"] = "Online accounts are for people 18 or older. A parent or guardian can register a child at reception."
    if len(password) < 8 or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        err["password"] = "Use 8 or more characters with a letter and a number."
    elif len(password.encode("utf-8")) > 72:
        err["password"] = "Use at most 72 characters."
    em_name = (data.get("emergency_name") or "").strip()
    em_phone = _clean_phone(data.get("emergency_phone"))
    if role == "Patient":
        if not _name_ok(em_name):
            err["emergency_name"] = "Use letters only."
        if _phone_error(data.get("emergency_phone")):
            err["emergency_phone"] = _phone_error(data.get("emergency_phone"))
        elif em_phone == phone:
            err["emergency_phone"] = "Use a different number from yours."
    clean = dict(role=role, first=first, last=last, email=email, phone=phone, gender=data.get("gender"),
                 dob=dob, password=password, em_name=em_name, em_phone=em_phone)
    return err, clean


@bp.post("/api/signup")
def signup():
    ip = client_ip()
    if count("signup", ip=ip, seconds=SIGNUP_HOURS * 3600) >= SIGNUP_MAX:
        return jsonify(ok=False, error="Too many accounts were created from this computer. Please try again later."), 429
    err, d = _validate_signup(request.get_json(silent=True) or {})
    if err:
        return jsonify(ok=False, errors=err, error="Please correct the highlighted fields."), 400

    taken = query("SELECT 1 FROM user_account WHERE email = %s OR phone = %s", (d["email"], d["phone"]))
    if taken:
        return jsonify(ok=False, error="An account with this email or phone already exists. Please log in."), 409

    pw_hash = bcrypt.hashpw(d["password"].encode("utf-8"), bcrypt.gensalt(10, prefix=b"2a")).decode("ascii")
    year = datetime.now().year
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT role_id FROM role WHERE name = %s", (d["role"],))
            role_id = cur.fetchone()["role_id"]
            cur.execute(
                "INSERT INTO user_account (role_id, first_name, last_name, email, phone, password_hash) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (role_id, d["first"], d["last"], d["email"], d["phone"], pw_hash),
            )
            user_id = cur.lastrowid

            if d["role"] == "Patient":
                # Next free patient number for this year (PT-2026-0010 ...). If two people sign up at the
                # same moment the UNIQUE key rejects the second one and we simply try the next number.
                for _ in range(5):
                    cur.execute(
                        "SELECT COALESCE(MAX(CAST(SUBSTRING_INDEX(patient_code, '-', -1) AS UNSIGNED)), 0) + 1 AS n "
                        "FROM patient WHERE patient_code LIKE %s", ("PT-%d-%%" % year,))
                    code = "PT-%d-%04d" % (year, cur.fetchone()["n"])
                    try:
                        cur.execute(
                            "INSERT INTO patient (patient_code, user_id, full_name, date_of_birth, gender, phone, email, status) "
                            "VALUES (%s, %s, %s, %s, %s, %s, %s, 'New')",
                            (code, user_id, d["first"] + " " + d["last"], d["dob"], d["gender"], d["phone"], d["email"]),
                        )
                        break
                    except pymysql.err.IntegrityError as e:
                        if "uq_patient_code" not in str(e):
                            raise
                else:
                    raise RuntimeError("Could not create a patient number.")
                cur.execute(
                    "INSERT INTO emergency_contact (patient_id, name, relationship, phone) VALUES (%s, %s, %s, %s)",
                    (_last_patient_id(cur, user_id), d["em_name"], "Not stated", d["em_phone"]),
                )
        conn.commit()
    except pymysql.err.IntegrityError:
        conn.rollback()      # two people used the same email/phone at the same moment
        return jsonify(ok=False, error="An account with this email or phone already exists. Please log in."), 409
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    hit("signup", ip=ip)                   # only a sign-up that worked counts
    _log(user_id, "SIGNUP", d["role"])
    session.clear()
    session["user_id"] = user_id
    return jsonify(ok=True, user={"id": "db-%s" % user_id, "role": d["role"], "first": d["first"], "last": d["last"],
                                  "email": d["email"], "phone": d["phone"]}), 201


def _last_patient_id(cur, user_id):
    cur.execute("SELECT patient_id FROM patient WHERE user_id = %s", (user_id,))
    return cur.fetchone()["patient_id"]


@bp.post("/api/login")
def login():
    data = request.get_json(silent=True) or {}
    ident = (data.get("identifier") or "").strip()
    password = data.get("password") or ""
    if not ident or not password:
        return jsonify(ok=False, error="Enter your email or phone number and your password."), 400

    key = ident.lower() if "@" in ident else _clean_phone(ident)

    # Too many wrong tries? Make the person wait. (Counted in the database, so a restart does not reset it.)
    ip = client_ip()
    w = WINDOW_MIN * 60
    if (count("login_fail", subject=key, ip=ip, seconds=w) >= MAX_FAILS
            or count("login_fail", ip=ip, seconds=w) >= IP_MAX_FAILS
            or count("login_fail", subject=key, seconds=w) >= ACCOUNT_MAX_FAILS):
        return jsonify(ok=False, error="Too many wrong attempts. Please wait %d minutes and try again." % WINDOW_MIN), 429

    column = "u.email" if "@" in ident else "u.phone"
    rows = query(
        "SELECT u.user_id, u.first_name, u.last_name, u.email, u.phone, u.password_hash, u.is_active, r.name AS role "
        "FROM user_account u JOIN role r ON r.role_id = u.role_id WHERE " + column + " = %s",
        (key,),
    )
    row = rows[0] if rows else None

    ok = _check(password, row["password_hash"] if row else _DUMMY_HASH.decode())
    if not (row and ok and row["is_active"]):
        hit("login_fail", key, ip)
        _log(row["user_id"] if row else None, "LOGIN_FAIL", key[:100])
        return jsonify(ok=False, error="Email or phone or password is not correct. Check them and try again."), 401

    clear("login_fail", key, ip)           # a correct password: forget the earlier wrong tries from this computer
    session.clear()
    session["user_id"] = row["user_id"]
    execute("UPDATE user_account SET last_login_at = NOW() WHERE user_id = %s", (row["user_id"],))
    _log(row["user_id"], "LOGIN", key[:100])
    return jsonify(ok=True, user=_public(row))


@bp.get("/api/me")
def me():
    uid = session.get("user_id")
    if not uid:
        return jsonify(ok=False), 401
    rows = query(
        "SELECT u.user_id, u.first_name, u.last_name, u.email, u.phone, r.name AS role "
        "FROM user_account u JOIN role r ON r.role_id = u.role_id WHERE u.user_id = %s AND u.is_active",
        (uid,),
    )
    if not rows:
        session.clear()
        return jsonify(ok=False), 401
    return jsonify(ok=True, user=_public(rows[0]))


@bp.post("/api/logout")
def logout():
    uid = session.get("user_id")
    if uid:
        _log(uid, "LOGOUT")
    session.clear()
    return jsonify(ok=True)
