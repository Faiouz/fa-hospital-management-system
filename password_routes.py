"""Forgot password, reset with a link, and change password.

    POST /api/password/forgot   {email}                 send a one-time link (always the same answer: nobody can find out which emails exist)
    POST /api/password/reset    {token, password}       set a new password with the link from the email
    POST /api/password/change   {current, password}     a signed-in person changes their own password

The link is valid for 30 minutes and works once. Only its SHA-256 hash is stored (table password_reset).
Needs 15_password_reset.sql and 14_rate_event.sql.
"""
import hashlib
import os
import re
import secrets

import bcrypt
from flask import Blueprint, jsonify, request, session

from auth_routes import EMAIL_RE, _check, _log
from db import execute, get_connection, query
from patient_routes import _me
from ratelimit import client_ip, count, hit
import mailer

bp = Blueprint("password_routes", __name__)

RESET_MINUTES = 30
BASE_URL = os.environ.get("FA_BASE_URL", "http://127.0.0.1:5001").rstrip("/")   # never taken from the request: nobody can fake it
GENERIC = "If that email belongs to an account, a reset link has been sent. It works for %d minutes." % RESET_MINUTES


def password_error(pw):
    if not isinstance(pw, str) or len(pw) < 8 or not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        return "Use 8 or more characters with a letter and a number."
    if len(pw.encode("utf-8")) > 72:
        return "Use at most 72 characters."
    return ""


def _hash(pw):
    return bcrypt.hashpw(pw.encode("utf-8"), bcrypt.gensalt(10, prefix=b"2a")).decode("ascii")


def _token_hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------------------------ forgot
@bp.post("/api/password/forgot")
def forgot():
    ip = client_ip()
    email = str((request.get_json(silent=True) or {}).get("email") or "").strip().lower()
    if not EMAIL_RE.match(email) or len(email) > 120:
        return jsonify(ok=False, error="Enter a valid email, like name@mail.com."), 400

    too_many = count("reset_req", ip=ip, seconds=3600) >= 5 or count("reset_req", subject=email, seconds=3600) >= 3
    hit("reset_req", email, ip)
    if too_many:                                  # same answer as always: nothing is revealed
        return jsonify(ok=True, message=GENERIC)

    rows = query("SELECT user_id FROM user_account WHERE email = %s AND is_active", (email,))
    if rows:
        uid = rows[0]["user_id"]
        token = secrets.token_urlsafe(32)
        conn = get_connection()
        try:
            with conn.cursor() as cur:
                cur.execute("UPDATE password_reset SET used_at = NOW() WHERE user_id = %s AND used_at IS NULL", (uid,))   # older links stop working
                cur.execute("INSERT INTO password_reset (user_id, token_hash, expires_at, ip) "
                            "VALUES (%s, %s, NOW() + INTERVAL %s MINUTE, %s)", (uid, _token_hash(token), RESET_MINUTES, ip))
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        _log(uid, "RESET_REQUEST", ip)
        mailer.send(email, "FA Hospital: reset your password",
                    "Hello,\n\nSomeone asked to reset the password of your FA Hospital account.\n"
                    "Open this link within %d minutes to choose a new password:\n\n%s/reset-password.html?token=%s\n\n"
                    "If it was not you, ignore this email: your password stays the same.\n" % (RESET_MINUTES, BASE_URL, token))
    return jsonify(ok=True, message=GENERIC)


# ------------------------------------------------------------------------------------ reset
@bp.post("/api/password/reset")
def reset():
    ip = client_ip()
    if count("reset_fail", ip=ip, seconds=600) >= 10:
        return jsonify(ok=False, error="Too many tries. Please wait 10 minutes."), 429
    body = request.get_json(silent=True) or {}
    token = str(body.get("token") or "")[:200]
    pw = body.get("password")

    rows = query("SELECT r.user_id, u.email FROM password_reset r JOIN user_account u ON u.user_id = r.user_id "
                 "WHERE r.token_hash = %s AND r.used_at IS NULL AND r.expires_at > NOW() AND u.is_active", (_token_hash(token),))
    if not rows:
        hit("reset_fail", "", ip)
        return jsonify(ok=False, error="This link is not valid or has expired. Please ask for a new one."), 400
    err = password_error(pw)
    if err:
        return jsonify(ok=False, errors={"password": err}, error=err), 400

    uid, email = rows[0]["user_id"], rows[0]["email"]
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE user_account SET password_hash = %s WHERE user_id = %s", (_hash(pw), uid))
            cur.execute("UPDATE password_reset SET used_at = NOW() WHERE user_id = %s AND used_at IS NULL", (uid,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    execute("DELETE FROM rate_event WHERE kind = 'login_fail' AND subject = %s", ((email or "").lower(),))   # they can log in at once
    _log(uid, "PASSWORD_RESET", ip)
    session.clear()
    return jsonify(ok=True)


# ------------------------------------------------------------------------------------ change
@bp.post("/api/password/change")
def change():
    me = _me()
    if not me:
        return jsonify(ok=False, error="Please log in again."), 401
    uid = me["user_id"]
    if count("pw_change_fail", subject=str(uid), seconds=600) >= 5:
        return jsonify(ok=False, error="Too many wrong tries. Please wait 10 minutes."), 429
    body = request.get_json(silent=True) or {}
    current, new = body.get("current"), body.get("password")
    row = query("SELECT password_hash FROM user_account WHERE user_id = %s", (uid,))[0]
    if not isinstance(current, str) or not _check(current, row["password_hash"]):
        hit("pw_change_fail", str(uid), client_ip())
        return jsonify(ok=False, errors={"current": "Your current password is not correct."}, error="Your current password is not correct."), 400
    err = password_error(new)
    if err:
        return jsonify(ok=False, errors={"password": err}, error=err), 400
    if new == current:
        return jsonify(ok=False, errors={"password": "Choose a password different from the current one."}, error="Choose a password different from the current one."), 400
    execute("UPDATE user_account SET password_hash = %s WHERE user_id = %s", (_hash(new), uid))
    _log(uid, "PASSWORD_CHANGE", client_ip())
    return jsonify(ok=True)
