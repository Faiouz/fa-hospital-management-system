"""Billing in the database (tables invoice, invoice_item, payment, view v_invoice_balance).

    GET  /api/billing                    open invoices and those of the last 30 days, and the finished visits that have no invoice yet  (Admin, Billing)
    POST /api/billing                    make the invoice of a finished visit: consultation + lab tests + dispensed medicines           (Billing)
    POST /api/billing/<id>/pay           record a payment                                                                               (Billing)
    POST /api/billing/<id>/void          cancel an invoice that has no payment                                                          (Billing)

Money is kept in cents. The server calculates every total, the browser never sends one.
The administrator can look but not change. Every change is written to audit_log.
"""
import re
from datetime import date

from flask import Blueprint, jsonify, request

from booking_routes import DOCTOR_NAME
from db import query
from patient_routes import _deny, _me
from visit_routes import Refuse, _log, _transaction

bp = Blueprint("billing_routes", __name__)

VIEW_ROLES = ("Admin", "Billing")
WRITE_ROLES = ("Billing",)
METHODS = ("Cash", "Card", "Bank transfer", "Insurance")
CONSULTATION_FEE_CENTS = 4000            # one flat consultation fee (the same as the demo invoice)
AMOUNT_OK = re.compile(r"^\d{1,7}(\.\d{1,2})?$")


def _invoices():
    rows = query("SELECT b.invoice_id, b.invoice_no, b.status, b.total_cents, b.paid_cents, b.balance_cents, i.issued_at, "
                 "p.patient_code, p.full_name "
                 "FROM v_invoice_balance b JOIN invoice i ON i.invoice_id = b.invoice_id JOIN patient p ON p.patient_id = b.patient_id "
                 "WHERE i.status IN ('Unpaid', 'Part paid') OR i.issued_at >= NOW() - INTERVAL 30 DAY "
                 "ORDER BY (i.status IN ('Paid', 'Void')), i.issued_at, i.invoice_id")
    if not rows:
        return []
    ids = [r["invoice_id"] for r in rows]
    marks = ",".join(["%s"] * len(ids))
    items, pays = {}, {}
    for i in query("SELECT invoice_id, description, quantity, unit_price_cents FROM invoice_item WHERE invoice_id IN (" + marks + ") ORDER BY item_id", ids):
        items.setdefault(i["invoice_id"], []).append({"desc": i["description"], "qty": i["quantity"], "price": i["unit_price_cents"]})
    for p in query("SELECT invoice_id, amount_cents, method, paid_at FROM payment WHERE invoice_id IN (" + marks + ") ORDER BY payment_id", ids):
        pays.setdefault(p["invoice_id"], []).append({"amount": p["amount_cents"], "method": p["method"], "at": p["paid_at"].isoformat(timespec="minutes")})
    return [{"id": r["invoice_id"], "no": r["invoice_no"], "who": r["full_name"], "pid": r["patient_code"], "status": r["status"],
             "issued": r["issued_at"].isoformat(timespec="minutes"), "total": int(r["total_cents"]), "paid": int(r["paid_cents"]),
             "balance": int(r["balance_cents"]), "items": items.get(r["invoice_id"], []), "payments": pays.get(r["invoice_id"], [])}
            for r in rows]


def _to_bill():
    rows = query("SELECT a.appointment_code, a.appointment_date, a.reason, p.patient_code, p.full_name, " + DOCTOR_NAME + " AS doctor "
                 "FROM appointment a JOIN patient p ON p.patient_id = a.patient_id "
                 "JOIN staff s ON s.staff_id = a.doctor_id JOIN user_account du ON du.user_id = s.user_id "
                 "WHERE a.status = 'Completed' AND a.appointment_date >= CURDATE() - INTERVAL 7 DAY "
                 "AND NOT EXISTS (SELECT 1 FROM invoice v WHERE v.appointment_id = a.appointment_id AND v.status <> 'Void') "
                 "ORDER BY a.appointment_date DESC, a.appointment_time DESC")
    return [{"visit": r["appointment_code"], "date": r["appointment_date"].isoformat(), "reason": r["reason"] or "",
             "who": r["full_name"], "pid": r["patient_code"], "doctor": r["doctor"]} for r in rows]


def _answer(me, **extra):
    return jsonify(ok=True, invoices=_invoices(), toBill=_to_bill(), **extra)


def _fail(me, e):
    body = {"ok": False, "error": e.message}
    if e.errors:
        body["errors"] = e.errors
    if e.status in (404, 409) and me:
        body["invoices"], body["toBill"] = _invoices(), _to_bill()
    return jsonify(body), e.status


def _cents(text):
    text = str(text if text is not None else "").strip()
    if not text:
        return None, "Enter the amount received."
    if not AMOUNT_OK.match(text):
        return None, "Use numbers only, with up to 2 decimals."
    whole, _, frac = text.partition(".")
    cents = int(whole) * 100 + int((frac + "00")[:2])
    if cents <= 0:
        return None, "Enter an amount greater than 0."
    return cents, ""


@bp.get("/api/billing")
def billing():
    me = _me()
    denied = _deny(me, VIEW_ROLES)
    if denied:
        return denied
    return _answer(me)


def _next_number(cur):
    prefix = "INV-%d-" % date.today().year
    cur.execute("SELECT COALESCE(MAX(CAST(SUBSTRING(invoice_no, %s) AS UNSIGNED)), 0) + 1 AS n FROM invoice WHERE invoice_no LIKE %s FOR UPDATE",
                (len(prefix) + 1, prefix + "%"))
    return prefix + "%04d" % cur.fetchone()["n"]


@bp.post("/api/billing")
def create():
    me = _me()
    denied = _deny(me, WRITE_ROLES)
    if denied:
        return denied
    code = str((request.get_json(silent=True) or {}).get("visit") or "").strip()
    if not code:
        return jsonify(ok=False, error="Choose a visit.", errors={"visit": "Choose a visit."}), 400
    try:
        with _transaction() as cur:
            cur.execute("SELECT appointment_id, patient_id, doctor_id, appointment_date, status FROM appointment "
                        "WHERE appointment_code = %s FOR UPDATE", (code,))
            v = cur.fetchone()
            if not v:
                raise Refuse("This visit no longer exists.", 404)
            if v["status"] != "Completed":
                raise Refuse("Only a finished visit can be invoiced.")
            cur.execute("SELECT 1 FROM invoice WHERE appointment_id = %s AND status <> 'Void'", (v["appointment_id"],))
            if cur.fetchone():
                raise Refuse("This visit already has an invoice.", 409)
            cur.execute("SELECT 1 FROM prescription r JOIN consultation c ON c.consultation_id = r.consultation_id "
                        "WHERE c.appointment_id = %s AND r.status = 'Issued'", (v["appointment_id"],))
            if cur.fetchone():
                raise Refuse("A prescription of this visit is still waiting at the pharmacy. Invoice after it is dispensed or cancelled.")
            lines = [("Consultation", 1, CONSULTATION_FEE_CENTS)]
            cur.execute("SELECT t.name, t.price_cents FROM lab_request r JOIN lab_test t ON t.lab_test_id = r.lab_test_id "
                        "WHERE r.patient_id = %s AND r.requested_by = %s AND DATE(r.requested_at) = %s ORDER BY r.lab_request_id",
                        (v["patient_id"], v["doctor_id"], v["appointment_date"]))
            lines += [(t["name"], 1, t["price_cents"]) for t in cur.fetchall()]
            cur.execute("SELECT m.name, m.strength, i.quantity, m.unit_price_cents FROM prescription r "
                        "JOIN consultation c ON c.consultation_id = r.consultation_id "
                        "JOIN prescription_item i ON i.prescription_id = r.prescription_id "
                        "JOIN medication m ON m.medication_id = i.medication_id "
                        "WHERE c.appointment_id = %s AND r.status = 'Dispensed' ORDER BY i.item_id", (v["appointment_id"],))
            lines += [(m["name"] + " " + m["strength"], m["quantity"], m["unit_price_cents"]) for m in cur.fetchall()]
            number = _next_number(cur)
            cur.execute("INSERT INTO invoice (invoice_no, patient_id, appointment_id, status) VALUES (%s, %s, %s, 'Unpaid')",
                        (number, v["patient_id"], v["appointment_id"]))
            inv_id = cur.lastrowid
            cur.executemany("INSERT INTO invoice_item (invoice_id, description, quantity, unit_price_cents) VALUES (%s, %s, %s, %s)",
                            [(inv_id,) + l for l in lines])
            _log(cur, me["user_id"], "INVOICE_CREATE", "invoice", str(inv_id), "%s %s %d line(s)" % (number, code, len(lines)))
    except Refuse as e:
        return _fail(me, e)
    return _answer(me, id=inv_id, message="Invoice %s was created." % number)


def _lock_invoice(cur, inv_id):
    cur.execute("SELECT invoice_id, invoice_no, status FROM invoice WHERE invoice_id = %s FOR UPDATE", (inv_id,))
    row = cur.fetchone()
    if not row:
        raise Refuse("This invoice no longer exists.", 404)
    cur.execute("SELECT COALESCE((SELECT SUM(quantity * unit_price_cents) FROM invoice_item WHERE invoice_id = %s), 0) AS total, "
                "COALESCE((SELECT SUM(amount_cents) FROM payment WHERE invoice_id = %s), 0) AS paid", (inv_id, inv_id))
    sums = cur.fetchone()
    row["total"], row["paid"] = int(sums["total"]), int(sums["paid"])
    return row


@bp.post("/api/billing/<int:inv_id>/pay")
def pay(inv_id):
    me = _me()
    denied = _deny(me, WRITE_ROLES)
    if denied:
        return denied
    body = request.get_json(silent=True) or {}
    cents, problem = _cents(body.get("amount"))
    method = str(body.get("method") or "")
    errors = {}
    if problem:
        errors["amount"] = problem
    if method not in METHODS:
        errors["method"] = "Choose how the patient paid."
    if errors:
        return jsonify(ok=False, error="Please correct the highlighted fields.", errors=errors), 400
    try:
        with _transaction() as cur:
            inv = _lock_invoice(cur, inv_id)
            if inv["status"] == "Void":
                raise Refuse("This invoice was cancelled.")
            balance = inv["total"] - inv["paid"]
            if balance <= 0:
                raise Refuse("This invoice is already paid in full.")
            if cents > balance:
                raise Refuse("The payment can't be more than the balance.", 400, {"amount": "The payment can't be more than the balance of %d.%02d." % (balance // 100, balance % 100)})
            cur.execute("INSERT INTO payment (invoice_id, amount_cents, method, received_by) VALUES (%s, %s, %s, %s)",
                        (inv_id, cents, method, me["user_id"]))
            full = cents == balance
            cur.execute("UPDATE invoice SET status = %s WHERE invoice_id = %s", ("Paid" if full else "Part paid", inv_id))
            _log(cur, me["user_id"], "PAYMENT", "invoice", str(inv_id), "%s %d cents %s" % (inv["invoice_no"], cents, method))
    except Refuse as e:
        return _fail(me, e)
    return _answer(me, full=full, balance=balance - cents)


@bp.post("/api/billing/<int:inv_id>/void")
def void(inv_id):
    me = _me()
    denied = _deny(me, WRITE_ROLES)
    if denied:
        return denied
    try:
        with _transaction() as cur:
            inv = _lock_invoice(cur, inv_id)
            if inv["status"] == "Void":
                raise Refuse("This invoice was already cancelled.")
            if inv["paid"] > 0:
                raise Refuse("This invoice has payments, so it cannot be cancelled.")
            cur.execute("UPDATE invoice SET status = 'Void' WHERE invoice_id = %s", (inv_id,))
            _log(cur, me["user_id"], "INVOICE_VOID", "invoice", str(inv_id), inv["invoice_no"])
    except Refuse as e:
        return _fail(me, e)
    return _answer(me, message="Invoice %s was cancelled." % inv["invoice_no"])
