"""Numbers for the Admin's charts page (reports.html).

    GET /api/reports      role Admin only

What it sends (only aggregate counts and totals; no patient names or individual records):
    days        the last 14 days (today included), oldest first: {date, visits, revenue}
                  visits  = visits with status Completed on that day
                  revenue = money RECEIVED that day (table payment), in cents
    outstanding money still to collect on open invoices (Unpaid / Part paid), in cents
    lowStock    medicines at or below their reorder level, the lowest first (at most 10)
    expired     how many medicines are past their expiry date
    doctors     completed visits per doctor in the last 30 days, the busiest first (at most 8)
    commonDiagnoses  most frequent selected ICD-10 diagnoses across completed visits (at most 10)

The days are calculated here in Python and sent to the database as parameters, so a day with no visits still
appears with 0 and the chart has no holes. Money is kept in cents, the page turns it into dollars.
"""
from datetime import date, datetime, timedelta

from flask import Blueprint, jsonify

from booking_routes import DOCTOR_NAME
from db import query
from patient_routes import _deny, _me

bp = Blueprint("report_routes", __name__)

CHART_DAYS = 14             # days shown in the visits and revenue charts
DOCTOR_DAYS = 30            # days counted for "busiest doctors"
LOW_STOCK_MAX = 10
DOCTORS_MAX = 8


def _as_day(value):
    """A database date (date, datetime or text) as 'YYYY-MM-DD'."""
    if isinstance(value, (date, datetime)):
        return value.strftime("%Y-%m-%d")
    return str(value)[:10]


def build_report(today):
    """Makes the whole answer. 'today' is a parameter so the tests can use a fixed day."""
    first = today - timedelta(days=CHART_DAYS - 1)
    doctors_from = today - timedelta(days=DOCTOR_DAYS - 1)
    after = today + timedelta(days=1)                      # paid_at is a date AND time: "before tomorrow" = "today or earlier"

    visits = {_as_day(r["d"]): int(r["n"]) for r in query(
        "SELECT appointment_date AS d, COUNT(*) AS n FROM appointment "
        "WHERE status = 'Completed' AND appointment_date BETWEEN %s AND %s GROUP BY appointment_date", (first, today))}
    revenue = {_as_day(r["d"]): int(r["cents"]) for r in query(
        "SELECT DATE(paid_at) AS d, SUM(amount_cents) AS cents FROM payment "
        "WHERE paid_at >= %s AND paid_at < %s GROUP BY DATE(paid_at)", (first, after))}
    days = []
    for n in range(CHART_DAYS):
        key = (first + timedelta(days=n)).strftime("%Y-%m-%d")
        days.append({"date": key, "visits": visits.get(key, 0), "revenue": revenue.get(key, 0)})

    owed = query("SELECT COALESCE(SUM(balance_cents), 0) AS cents FROM v_invoice_balance WHERE status IN ('Unpaid', 'Part paid')")
    low = query("SELECT name, strength, stock_qty, reorder_level FROM medication WHERE stock_qty <= reorder_level "
                "ORDER BY stock_qty / GREATEST(reorder_level, 1), name LIMIT " + str(LOW_STOCK_MAX))
    expired = query("SELECT COUNT(*) AS n FROM medication WHERE expiry_date IS NOT NULL AND expiry_date < %s", (today,))
    common = query("SELECT COALESCE(c.diagnosis_code, 'Free text') AS code, COALESCE(dc.title, c.diagnosis) AS title, COUNT(*) AS visits "
                   "FROM consultation c JOIN appointment a ON a.appointment_id = c.appointment_id "
                   "LEFT JOIN diagnosis_code dc ON dc.code = c.diagnosis_code "
                   "WHERE c.is_complete = 1 AND a.status = 'Completed' "
                   "AND COALESCE(dc.title, c.diagnosis) IS NOT NULL AND TRIM(COALESCE(dc.title, c.diagnosis)) <> '' "
                   "GROUP BY c.diagnosis_code, dc.title, c.diagnosis ORDER BY visits DESC, code LIMIT 10")

    docs = query("SELECT " + DOCTOR_NAME + " AS name, COUNT(*) AS n FROM appointment a "
                 "JOIN staff s ON s.staff_id = a.doctor_id JOIN user_account du ON du.user_id = s.user_id "
                 "WHERE a.status = 'Completed' AND a.appointment_date BETWEEN %s AND %s "
                 "GROUP BY a.doctor_id, du.first_name, du.last_name ORDER BY n DESC, du.last_name, du.first_name LIMIT " + str(DOCTORS_MAX),
                 (doctors_from, today))

    return {
        "days": days,
        "visitsTotal": sum(d["visits"] for d in days),
        "revenueTotal": sum(d["revenue"] for d in days),
        "outstanding": int(owed[0]["cents"]) if owed else 0,
        "lowStock": [{"name": (m["name"] + " " + (m["strength"] or "")).strip(), "qty": int(m["stock_qty"]), "reorder": int(m["reorder_level"])} for m in low],
        "expired": int(expired[0]["n"]) if expired else 0,
        "doctors": [{"name": d["name"], "visits": int(d["n"])} for d in docs],
        "commonDiagnoses": [{"code": d["code"], "title": d["title"] or d["code"], "visits": int(d["visits"])} for d in common],
        "chartDays": CHART_DAYS,
        "doctorDays": DOCTOR_DAYS,
    }


@bp.get("/api/reports")
def reports():
    me = _me()
    denied = _deny(me, ("Admin",))
    if denied:
        return denied
    return jsonify(ok=True, **build_report(date.today()))
