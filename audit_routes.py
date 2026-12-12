"""The audit log page for the Admin (audit.html): who did what, and when. Read only.

    GET /api/audit        role Admin only. One page of entries, newest first, with the totals for the tiles
    GET /api/audit.csv    role Admin only. The same filter as a CSV file (at most 5000 rows). The export itself is written to audit_log

Filters (all optional, combined with AND), sent as the query string:
    category   one of CATEGORIES below (sign-in, records, patients, visits, consultation, lab, pharmacy, billing, staff)
    user       the user_id of the person who did it
    q          text searched in the action, table, record and details
    from, to   dates YYYY-MM-DD (both days included)
    page, size page number (1...) and rows per page (25, 50 or 100)

Entries are never changed or deleted here. The details column is shown as it was saved: the other modules already keep
passwords, results, doses and card data out of it. The CSV protects the spreadsheet: a cell that starts with = + - @ gets an
apostrophe in front, so Excel cannot run it as a formula.
"""
import csv
import io
import re
from datetime import date, datetime, timedelta

from flask import Blueprint, Response, jsonify, request

from db import query
from patient_routes import _deny, _me
from visit_routes import _log, _transaction

bp = Blueprint("audit_routes", __name__)

ADMIN = ("Admin",)
SIZES = (25, 50, 100)
CSV_MAX = 5000

# filter name -> (label on the page, the action prefixes that belong to it)
CATEGORIES = {
    "signin":       ("Sign-in and passwords", ("LOGIN", "LOGOUT", "SIGNUP", "RESET_", "PASSWORD_")),
    "records":      ("Medical records opened", ("HISTORY_VIEW", "PDF_VIEW", "ASSISTANT_READ_RECORDS")),
    "patients":     ("Patients", ("PATIENT_",)),
    "visits":       ("Bookings and queue", ("BOOKING_", "VISIT_")),
    "consultation": ("Consultations", ("CONSULT_", "VITALS_")),
    "lab":          ("Laboratory", ("LAB_",)),
    "pharmacy":     ("Pharmacy", ("RX_", "STOCK_", "MEDICINE_")),
    "billing":      ("Billing", ("INVOICE_", "PAYMENT")),
    "staff":        ("Staff and leave", ("STAFF_", "LEAVE_")),
}

# the words shown instead of the code (an action not in this list is shown as readable text made from its code)
LABELS = {
    "LOGIN": "Signed in", "LOGOUT": "Signed out", "LOGIN_FAIL": "Failed sign-in", "SIGNUP": "Account created (sign-up)",
    "RESET_REQUEST": "Password reset requested", "PASSWORD_RESET": "Password reset", "PASSWORD_CHANGE": "Password changed",
    "HISTORY_VIEW": "Opened diagnosis history", "PDF_VIEW": "Opened a PDF document", "ASSISTANT_READ_RECORDS": "Assistant read records",
    "PATIENT_CREATE": "Patient registered", "PATIENT_UPDATE": "Patient changed", "PATIENT_DELETE": "Patient removed",
    "BOOKING_CREATE": "Visit booked", "BOOKING_CANCEL": "Visit cancelled", "BOOKING_RESCHEDULE": "Visit moved",
    "VISIT_CHECKIN": "Patient checked in", "VISIT_CALL": "Patient called", "VISIT_NOSHOW": "Marked as no-show",
    "VISIT_DELAY_NOTICE": "Delay notice sent",
    "VITALS_SAVE": "Vital signs saved", "CONSULT_DRAFT_SAVE": "Consultation draft saved", "CONSULT_COMPLETE": "Consultation completed",
    "CONSULT_INCOMPLETE": "Consultation left incomplete",
    "LAB_REQUEST": "Lab test requested", "LAB_COLLECT": "Sample collected", "LAB_START": "Test started", "LAB_RESULT": "Result entered",
    "RX_ALLERGY_OVERRIDE": "Allergy warning overridden", "STOCK_ADD": "Stock added", "MEDICINE_CREATE": "Medicine added",
    "MEDICINE_DELETE": "Medicine removed",
    "INVOICE_CREATE": "Invoice created", "INVOICE_VOID": "Invoice voided", "PAYMENT": "Payment received",
    "STAFF_CREATE": "Staff member added", "STAFF_UPDATE": "Staff member changed", "STAFF_PASSWORD": "Temporary password set",
    "STAFF_SCHEDULE": "Working hours changed", "LEAVE_ADD": "Leave added", "LEAVE_REMOVE": "Leave removed",
    "AUDIT_EXPORT": "Audit log exported",
}

# actions the Admin should notice first: red = something went wrong or cannot be undone, amber = sensitive data or access
BAD = {"LOGIN_FAIL", "PATIENT_DELETE", "INVOICE_VOID", "MEDICINE_DELETE", "RX_ALLERGY_OVERRIDE", "VISIT_NOSHOW"}
WARN = {"HISTORY_VIEW", "PDF_VIEW", "ASSISTANT_READ_RECORDS", "STAFF_PASSWORD", "PASSWORD_RESET", "PASSWORD_CHANGE",
        "STAFF_CREATE", "AUDIT_EXPORT"}

DATE_OK = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _prefix_test(prefixes):
    """SQL that is true when the action starts with one of the prefixes (no LIKE, so '_' and '%' mean nothing special)."""
    sql = " OR ".join("LEFT(a.action, %s) = %s" for _ in prefixes)
    params = []
    for p in prefixes:
        params += [len(p), p]
    return "(" + sql + ")", params


def category_of(action):
    for key, (_label, prefixes) in CATEGORIES.items():
        if any(action.startswith(p) for p in prefixes):
            return key
    return "other"


def label_of(action):
    return LABELS.get(action) or action.replace("_", " ").capitalize()


def tone_of(action):
    return "bad" if action in BAD else "warn" if action in WARN else "mute"


def _day(value):
    """'YYYY-MM-DD' as a date, or None when it is empty or not a real date."""
    value = (value or "").strip()
    if not DATE_OK.match(value):
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def _filters(args):
    """The WHERE part of the query for the filters in the address. Returns (sql, params, cleaned filters)."""
    where, params, used = [], [], {}

    cat = (args.get("category") or "").strip()
    if cat in CATEGORIES:
        sql, p = _prefix_test(CATEGORIES[cat][1])
        where.append(sql)
        params += p
        used["category"] = cat

    uid = (args.get("user") or "").strip()
    if uid.isdigit():
        where.append("a.user_id = %s")
        params.append(int(uid))
        used["user"] = int(uid)

    text = re.sub(r"\s+", " ", (args.get("q") or "").strip())[:60]
    if text:
        where.append("LOCATE(%s, CONCAT_WS(' ', a.action, a.table_name, a.record_id, a.details)) > 0")
        params.append(text)
        used["q"] = text

    start, end = _day(args.get("from")), _day(args.get("to"))
    if start:
        where.append("a.created_at >= %s")
        params.append(start)
        used["from"] = start.isoformat()
    if end:
        where.append("a.created_at < %s")                  # created_at has a time: "before the next day" = "that day or earlier"
        params.append(end + timedelta(days=1))
        used["to"] = end.isoformat()
    return (" WHERE " + " AND ".join(where)) if where else "", params, used


ENTRY_SQL = ("SELECT a.log_id, a.action, a.table_name, a.record_id, a.details, a.created_at, a.user_id, "
             "CONCAT(u.first_name, ' ', u.last_name) AS who, r.name AS role "
             "FROM audit_log a LEFT JOIN user_account u ON u.user_id = a.user_id LEFT JOIN role r ON r.role_id = u.role_id")


def _entry(r):
    at = r["created_at"]
    action = r["action"] or ""
    return {"id": int(r["log_id"]), "at": at.isoformat(timespec="seconds") if isinstance(at, (date, datetime)) else str(at),
            "who": r["who"] or "", "role": r["role"] or "", "userId": r["user_id"],
            "action": action, "label": label_of(action), "category": category_of(action), "tone": tone_of(action),
            "table": r["table_name"] or "", "record": r["record_id"] or "", "details": r["details"] or ""}


def _tiles():
    """The four numbers on top of the page. They do not depend on the filter."""
    bad = tuple(sorted(BAD))
    sens = ("HISTORY_VIEW", "PDF_VIEW", "ASSISTANT_READ_RECORDS")
    row = query(
        "SELECT COUNT(*) AS total, "
        "COALESCE(SUM(created_at >= NOW() - INTERVAL 1 DAY), 0) AS day, "
        "COALESCE(SUM(action = 'LOGIN_FAIL' AND created_at >= NOW() - INTERVAL 1 DAY), 0) AS failed, "
        "COALESCE(SUM(action IN (" + ", ".join(["%s"] * len(sens)) + ") AND created_at >= NOW() - INTERVAL 7 DAY), 0) AS opened, "
        "COALESCE(SUM(action IN (" + ", ".join(["%s"] * len(bad)) + ") AND created_at >= NOW() - INTERVAL 7 DAY), 0) AS notice "
        "FROM audit_log", sens + bad)
    r = row[0] if row else {}
    return {"total": int(r.get("total") or 0), "last24h": int(r.get("day") or 0), "failedLogins24h": int(r.get("failed") or 0),
            "recordsOpened7d": int(r.get("opened") or 0), "needAttention7d": int(r.get("notice") or 0)}


def _people():
    """Everyone who appears in the log, for the 'Who' filter."""
    rows = query("SELECT u.user_id, CONCAT(u.first_name, ' ', u.last_name) AS name, r.name AS role FROM user_account u "
                 "JOIN role r ON r.role_id = u.role_id WHERE u.user_id IN (SELECT DISTINCT user_id FROM audit_log WHERE user_id IS NOT NULL) "
                 "ORDER BY u.first_name, u.last_name")
    return [{"id": p["user_id"], "name": p["name"], "role": p["role"]} for p in rows]


def build_page(args):
    """The answer of /api/audit. 'args' is the query string (a dict), so the tests need no browser."""
    where, params, used = _filters(args)
    try:
        size = int(args.get("size") or SIZES[1])
    except ValueError:
        size = SIZES[1]
    size = size if size in SIZES else SIZES[1]

    found = query("SELECT COUNT(*) AS n FROM audit_log a" + where, tuple(params))
    total = int(found[0]["n"]) if found else 0
    pages = max(1, -(-total // size))
    try:
        page = int(args.get("page") or 1)
    except ValueError:
        page = 1
    page = min(max(page, 1), pages)

    rows = query(ENTRY_SQL + where + " ORDER BY a.log_id DESC LIMIT " + str(size) + " OFFSET " + str((page - 1) * size), tuple(params))
    return {"entries": [_entry(r) for r in rows], "total": total, "page": page, "pages": pages, "size": size, "filter": used,
            "tiles": _tiles(), "people": _people(),
            "categories": [{"key": k, "label": v[0]} for k, v in CATEGORIES.items()]}


def _safe_cell(value):
    """Stops a spreadsheet from running a cell as a formula."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def build_csv(args):
    where, params, _used = _filters(args)
    rows = query(ENTRY_SQL + where + " ORDER BY a.log_id DESC LIMIT " + str(CSV_MAX), tuple(params))
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Entry", "Date and time", "Who", "Role", "Action", "Meaning", "Table", "Record", "Details"])
    for r in rows:
        e = _entry(r)
        w.writerow([_safe_cell(x) for x in (e["id"], e["at"].replace("T", " "), e["who"] or "(not signed in)", e["role"], e["action"],
                                            e["label"], e["table"], e["record"], e["details"])])
    return out.getvalue(), len(rows)


@bp.get("/api/audit")
def audit():
    me = _me()
    denied = _deny(me, ADMIN)
    if denied:
        return denied
    return jsonify(ok=True, **build_page(request.args))


@bp.get("/api/audit.csv")
def audit_csv():
    me = _me()
    denied = _deny(me, ADMIN)
    if denied:
        return denied
    text, count = build_csv(request.args)
    _where, _params, used = _filters(request.args)
    note = ("%d rows" % count) + ("; " + ", ".join("%s=%s" % (k, v) for k, v in used.items()) if used else "")
    try:
        with _transaction() as cur:                        # no entry, no file: an export must always leave a trace
            _log(cur, me["user_id"], "AUDIT_EXPORT", "audit_log", None, note[:255])
    except Exception as e:
        print("FA audit: could not write the export entry:", e)
        return jsonify(ok=False, error="The export could not be recorded, so no file was made. Try again."), 500
    resp = Response("\ufeff" + text, mimetype="text/csv")          # the first mark makes Excel read the text as UTF-8
    resp.headers["Content-Disposition"] = 'attachment; filename="audit-log-%s.csv"' % date.today().isoformat()
    resp.headers["Cache-Control"] = "no-store"
    return resp
