"""In-app notifications (the bell icon).

    GET  /api/notifications          the signed-in person's latest notifications and how many are unread
    POST /api/notifications/read     mark one notification (body: {"id": 5}) or all of them (empty body) as read

A person only ever sees and changes their own notifications (every query has "user_id = me").
Other route files create notifications with notify_user() / notify_role(), inside the SAME database transaction as the
change that caused them: if that change is undone, the notification is undone too.
A notification never contains the result text, doses or notes, only who/what/where to look.
"""
import pymysql
from flask import Blueprint, jsonify, request

from db import query, execute
from patient_routes import _me

bp = Blueprint("notification_routes", __name__)

SHOW = 20            # how many notifications the bell lists
MAX_MESSAGE = 200


def notify_user(cur, user_id, kind, message, link=""):
    """Add one notification for one person. Call it inside the open transaction (cur)."""
    try:
        cur.execute("INSERT INTO notification (user_id, kind, message, link) VALUES (%s, %s, %s, %s)",
                    (user_id, kind, message[:MAX_MESSAGE], link))
    except pymysql.err.ProgrammingError:
        pass         # the table does not exist yet (18_notifications.sql not run): the real work must not fail because of it


def notify_role(cur, role, kind, message, link=""):
    """Add the same notification for every active person with this role (for example every pharmacist)."""
    try:
        cur.execute("INSERT INTO notification (user_id, kind, message, link) "
                    "SELECT u.user_id, %s, %s, %s FROM user_account u JOIN role r ON r.role_id = u.role_id "
                    "WHERE r.name = %s AND u.is_active", (kind, message[:MAX_MESSAGE], link, role))
    except pymysql.err.ProgrammingError:
        pass


@bp.get("/api/notifications")
def list_notifications():
    me = _me()
    if not me:
        return jsonify(ok=False, error="Please log in again."), 401
    try:
        unread = query("SELECT COUNT(*) AS n FROM notification WHERE user_id = %s AND NOT is_read", (me["user_id"],))[0]["n"]
        rows = query("SELECT notification_id, kind, message, link, is_read, created_at FROM notification "
                     "WHERE user_id = %s ORDER BY notification_id DESC LIMIT %s", (me["user_id"], SHOW))
    except pymysql.err.ProgrammingError:
        return jsonify(ok=True, unread=0, items=[])
    return jsonify(ok=True, unread=int(unread), items=[
        {"id": r["notification_id"], "kind": r["kind"], "message": r["message"], "link": r["link"],
         "read": bool(r["is_read"]), "at": r["created_at"].isoformat(timespec="seconds")} for r in rows])


@bp.post("/api/notifications/read")
def mark_read():
    me = _me()
    if not me:
        return jsonify(ok=False, error="Please log in again."), 401
    body = request.get_json(silent=True) or {}
    try:
        if body.get("id") is not None:
            try:
                nid = int(body.get("id"))
            except (TypeError, ValueError):
                return jsonify(ok=False, error="Unknown notification."), 400
            execute("UPDATE notification SET is_read = 1 WHERE notification_id = %s AND user_id = %s", (nid, me["user_id"]))
        else:
            execute("UPDATE notification SET is_read = 1 WHERE user_id = %s AND NOT is_read", (me["user_id"],))
    except pymysql.err.ProgrammingError:
        pass
    return jsonify(ok=True)
