"""Reception creates a login for a patient who was registered at the desk.

    GET  /api/patients/<code>/login   does this patient already have a login?      (Admin, Receptionist)
    POST /api/patients/<code>/login   {email}  create the login and email a link   (Admin, Receptionist)

The patient gets an email with a one-time link (valid 72 hours) to choose their own password.
Reception never sees or sets the password. The link is NOT shown on screen: it only goes to the patient's email.
If the patient already has a login but never signed in, the same call sends a fresh link.
Needs 15_password_reset.sql (the password_reset table).
"""
import secrets

import pymysql
from flask import Blueprint, jsonify, request

import mailer
from auth_routes import EMAIL_RE
from db import get_connection, query
from password_routes import BASE_URL, _hash, _token_hash
from patient_routes import WRITE_ROLES, _age, _deny, _log, _me

bp = Blueprint("patient_login_routes", __name__)

SETUP_HOURS = 72


def _split_name(full):
    parts = (full or "").strip().split()
    if len(parts) < 2:
        return (parts[0] if parts else "Patient"), "-"
    return " ".join(parts[:-1]), parts[-1]


def _patient(code):
    rows = query("SELECT p.patient_id, p.patient_code, p.full_name, p.date_of_birth, p.phone, p.user_id, "
                 "u.email AS login_email, u.last_login_at "
                 "FROM patient p LEFT JOIN user_account u ON u.user_id = p.user_id WHERE p.patient_code = %s", (code,))
    return rows[0] if rows else None


@bp.get("/api/patients/<code>/login")
def status(code):
    me = _me()
    denied = _deny(me, WRITE_ROLES)
    if denied:
        return denied
    p = _patient(code)
    if not p:
        return jsonify(ok=False, error="Patient not found."), 404
    return jsonify(ok=True, hasLogin=bool(p["user_id"]), neverSignedIn=bool(p["user_id"]) and p["last_login_at"] is None,
                   adult=_age(p["date_of_birth"]) >= 18)


@bp.post("/api/patients/<code>/login")
def create_login(code):
    me = _me()
    denied = _deny(me, WRITE_ROLES)
    if denied:
        return denied
    p = _patient(code)
    if not p:
        return jsonify(ok=False, error="Patient not found."), 404

    token = secrets.token_urlsafe(32)
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            if p["user_id"]:
                # Already has a login: only a patient who has never signed in gets a fresh link.
                if p["last_login_at"] is not None:
                    return jsonify(ok=False, error="This patient already has a login. They can use 'Forgot password' on the login page."), 409
                uid, email, action = p["user_id"], p["login_email"], "PATIENT_LOGIN_RESEND"
            else:
                if _age(p["date_of_birth"]) < 18:
                    return jsonify(ok=False, error="Online accounts are for people 18 or older. A parent or guardian can use the reception desk."), 400
                email = str((request.get_json(silent=True) or {}).get("email") or "").strip().lower()
                if not EMAIL_RE.match(email) or len(email) > 120:
                    return jsonify(ok=False, error="Enter a valid email, like name@mail.com."), 400
                cur.execute("SELECT 1 FROM user_account WHERE email = %s", (email,))
                if cur.fetchone():
                    return jsonify(ok=False, error="Another account already uses this email."), 409
                cur.execute("SELECT role_id FROM role WHERE name = 'Patient'")
                role_id = cur.fetchone()["role_id"]
                phone = "".join(ch for ch in (p["phone"] or "") if ch.isdigit() or ch == "+")
                cur.execute("SELECT 1 FROM user_account WHERE phone = %s", (phone,))
                if not phone or cur.fetchone():
                    phone = None                         # the number is already used by another login: the email is enough
                first, last = _split_name(p["full_name"])
                cur.execute("INSERT INTO user_account (role_id, first_name, last_name, email, phone, password_hash) "
                            "VALUES (%s, %s, %s, %s, %s, %s)",
                            (role_id, first[:60], last[:60], email, phone, _hash(secrets.token_urlsafe(32))))   # nobody knows this password
                uid, action = cur.lastrowid, "PATIENT_LOGIN_CREATE"
                cur.execute("UPDATE patient SET user_id = %s, email = %s WHERE patient_id = %s", (uid, email, p["patient_id"]))

            cur.execute("UPDATE password_reset SET used_at = NOW() WHERE user_id = %s AND used_at IS NULL", (uid,))
            cur.execute("INSERT INTO password_reset (user_id, token_hash, expires_at, ip) "
                        "VALUES (%s, %s, NOW() + INTERVAL %s HOUR, %s)", (uid, _token_hash(token), SETUP_HOURS, "reception"))
            _log(cur, me["user_id"], action, code, email)
        conn.commit()
    except pymysql.err.IntegrityError:
        conn.rollback()
        return jsonify(ok=False, error="Another account already uses this email or phone."), 409
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    sent = mailer.send(email, "FA Hospital: your patient account",
                       "Hello,\n\nFA Hospital has created an online account for you (patient number %s).\n"
                       "Open this link within %d hours to choose your password:\n\n%s/reset-password.html?token=%s\n\n"
                       "After that, log in with this email address and your new password.\n"
                       "If you did not expect this email, you can ignore it.\n" % (code, SETUP_HOURS, BASE_URL, token))
    msg = ("A link to set a password was sent to %s." % email) if sent else \
          "The login was created, but the email could not be sent (email is not set up). Use the patient's 'Forgot password' on the login page, or set FA_SMTP_HOST."
    return jsonify(ok=True, emailed=sent, message=msg), 201
