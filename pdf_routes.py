"""PDF documents: a prescription, a lab result and an invoice. They open in the browser tab (the browser's own buttons
print or save them). Add ?download=1 to the address and the browser saves the file instead (the "Download PDF" buttons).

    GET /api/prescriptions/<id>/pdf    Doctor (own prescriptions only), Pharmacist, Admin, Patient (own only)
    GET /api/labs/<id>/pdf             Doctor (own requests only), Lab, Admin, Patient (own only); only when the result is ready
    GET /api/billing/<id>/pdf          Billing, Admin, Patient (own only)

Rules, the same as everywhere else in the project:
  * The role is checked on the server. Lab, Receptionist and Visitor get "not allowed".
  * A Doctor receives only prescriptions that doctor wrote. A Patient receives only their own documents
    (found through patient.user_id; the patient never sends a patient number).
  * If the document does not exist OR belongs to somebody else, the answer is the same "not found",
    so nobody can find out which numbers exist.
  * Every PDF that is opened is written to audit_log (action PDF_VIEW).
  * The PDF is made from the database. Nothing the browser sends is printed on it. Money is in cents.

The library "reportlab" makes the PDF (pip install reportlab, already in requirements.txt).
Its standard fonts know Latin letters only (English, French, Spanish ...). Other letters would print
wrongly, so they are replaced with "?". Arabic and Chinese need an extra font file (see item 6 of the to-do list).
"""
import re
from datetime import datetime
from io import BytesIO
from xml.sax.saxutils import escape

from flask import Blueprint, Response, jsonify, request
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from booking_routes import DOCTOR_NAME
from db import execute, query
from patient_routes import _deny, _me

bp = Blueprint("pdf_routes", __name__)

# Placeholders: the same details as in hospital_info.txt. Change them to the real ones.
HOSPITAL = "FA Hospital"
CONTACT = "Phone: +000 000 0000   |   Email: info@fahospital.example"
CURRENCY = "$"                      # the same symbol as F.CURRENCY in static/flow.js

RX_ROLES = ("Admin", "Pharmacist", "Doctor", "Patient")
INVOICE_ROLES = ("Admin", "Billing", "Patient")
LAB_ROLES = ("Admin", "Doctor", "Lab", "Patient")

GREY = colors.HexColor("#555555")
LINE = colors.HexColor("#999999")


# ---------------------------------------------------------------- small helpers
def _txt(value):
    """Text that is safe inside a PDF paragraph: letters outside Latin-1 become '?', and < > & are escaped
    (the paragraph reads a little markup, so '<b>' typed into a description must not be taken as markup)."""
    text = "" if value is None else str(value)
    return escape(text.encode("latin-1", "replace").decode("latin-1"))


def _money(cents):
    return CURRENCY + "{:.2f}".format(int(cents or 0) / 100)


def _day(value):
    return str(value)[:10] if value else ""


def _stamp(value):
    return str(value)[:16] if value else ""


def _file_part(text):
    """A safe piece of a file name: letters, digits and hyphens only."""
    return re.sub(r"[^A-Za-z0-9-]", "", str(text)) or "document"


def _log_view(me, table, record_id):
    """Write the look into audit_log. A logging problem must never stop the document from opening."""
    try:
        execute("INSERT INTO audit_log (user_id, action, table_name, record_id, details) VALUES (%s, 'PDF_VIEW', %s, %s, %s)",
                (me["user_id"], table, str(record_id), me["role"]))
    except Exception:
        pass


def _not_found():
    return jsonify(ok=False, error="Document not found."), 404


# ---------------------------------------------------------------- the PDF layout (plain and printable)
def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("t", parent=base["Title"], fontName="Helvetica-Bold", fontSize=16, alignment=0, spaceAfter=0),
        "hospital": ParagraphStyle("h", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=13, leading=17),
        "small": ParagraphStyle("s", parent=base["Normal"], fontSize=8.5, textColor=GREY),
        "text": ParagraphStyle("p", parent=base["Normal"], fontSize=10, leading=13),
        "head": ParagraphStyle("hd", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=9.5),
    }


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(GREY)
    canvas.drawString(20 * mm, 12 * mm, "Printed " + datetime.now().strftime("%Y-%m-%d %H:%M") + "  |  " + HOSPITAL)
    canvas.drawRightString(190 * mm, 12 * mm, "Page %d" % doc.page)
    canvas.restoreState()


def _build(title, label, number, who_lines, body, note=""):
    """Puts the parts together and returns the PDF as bytes."""
    st = _styles()
    out = BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=20 * mm,
                            title=title + " " + str(number), author=HOSPITAL)
    story = [Paragraph(_txt(HOSPITAL), st["hospital"]), Paragraph(_txt(CONTACT), st["small"]), Spacer(1, 6 * mm),
             Paragraph(_txt(title), st["title"]), Paragraph(_txt(label + " " + str(number)), st["text"]), Spacer(1, 4 * mm)]
    rows = [[Paragraph(_txt(k), st["head"]), Paragraph(_txt(v), st["text"])] for k, v in who_lines if v]
    box = Table(rows, colWidths=[35 * mm, 135 * mm])
    box.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                             ("LINEABOVE", (0, 0), (-1, 0), 0.6, LINE), ("LINEBELOW", (0, -1), (-1, -1), 0.6, LINE)]))
    story += [box, Spacer(1, 6 * mm)] + body
    if note:
        story += [Spacer(1, 8 * mm), Paragraph(_txt(note), st["small"])]
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return out.getvalue()


def _table(header, rows, widths, right_cols=()):
    st = _styles()
    data = [[Paragraph(_txt(h), st["head"]) for h in header]]
    data += [[Paragraph(_txt(c), st["text"]) for c in r] for r in rows]
    t = Table(data, colWidths=widths, repeatRows=1)
    style = [("GRID", (0, 0), (-1, -1), 0.4, LINE), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEEEEE")),
             ("VALIGN", (0, 0), (-1, -1), "TOP")]
    for c in right_cols:
        style.append(("ALIGN", (c, 0), (c, -1), "RIGHT"))
    t.setStyle(TableStyle(style))
    return t


def _pdf_response(data, filename):
    resp = Response(data, mimetype="application/pdf")
    # inline = open in the browser tab; attachment (address ends with ?download=1) = the browser saves the file
    how = "attachment" if request.args.get("download") == "1" else "inline"
    resp.headers["Content-Disposition"] = '%s; filename="%s"' % (how, filename)
    return resp


# ---------------------------------------------------------------- prescription
@bp.get("/api/prescriptions/<int:rx_id>/pdf")
def prescription_pdf(rx_id):
    me = _me()
    denied = _deny(me, RX_ROLES)
    if denied:
        return denied

    sql = ("SELECT r.prescription_id, r.status, r.issued_at, r.dispensed_at, p.patient_code, p.full_name, p.date_of_birth, p.gender, "
           + DOCTOR_NAME + " AS doctor, doc.specialty "
           "FROM prescription r JOIN patient p ON p.patient_id = r.patient_id "
           "JOIN staff s ON s.staff_id = r.doctor_id JOIN user_account du ON du.user_id = s.user_id "
           "LEFT JOIN doctor doc ON doc.staff_id = s.staff_id WHERE r.prescription_id = %s")
    args = [rx_id]
    if me["role"] == "Doctor":                  # a doctor: only their own prescriptions
        sql += " AND s.user_id = %s"
        args.append(me["user_id"])
    elif me["role"] == "Patient":               # a patient: only their own
        sql += " AND p.user_id = %s"
        args.append(me["user_id"])
    rows = query(sql, args)
    if not rows:
        return _not_found()
    r = rows[0]

    items = query("SELECT m.name, m.strength, pi.dosage, pi.duration_days, pi.quantity FROM prescription_item pi "
                  "JOIN medication m ON m.medication_id = pi.medication_id WHERE pi.prescription_id = %s ORDER BY pi.item_id", (rx_id,))
    lines = [[str(n + 1), (i["name"] + " " + (i["strength"] or "")).strip(), i["dosage"] or "",
              (str(i["duration_days"]) + " days") if i["duration_days"] else "", str(i["quantity"])] for n, i in enumerate(items)]
    body = [_table(["No.", "Medicine", "How to take it", "For", "Quantity"], lines,
                   [12 * mm, 62 * mm, 56 * mm, 20 * mm, 20 * mm], right_cols=(4,))]
    if not lines:
        body = [Paragraph("This prescription has no medicines.", _styles()["text"])]

    status = r["status"] + (" on " + _day(r["dispensed_at"]) if r["status"] == "Dispensed" and r["dispensed_at"] else "")
    who = [("Patient", r["full_name"]), ("Patient ID", r["patient_code"]), ("Date of birth", _day(r["date_of_birth"])),
           ("Gender", r["gender"] or ""), ("Prescribed by", r["doctor"] + (", " + r["specialty"] if r["specialty"] else "")),
           ("Date", _stamp(r["issued_at"])), ("Status", status)]
    note = "Take the medicines as written. Ask the pharmacist if something is not clear."
    if r["status"] == "Cancelled":
        note = "THIS PRESCRIPTION WAS CANCELLED. Do not use it."
    data = _build("Prescription", "Prescription No.", rx_id, who, body, note)
    _log_view(me, "prescription", rx_id)
    return _pdf_response(data, "Prescription-%d.pdf" % rx_id)


# ---------------------------------------------------------------- lab result
@bp.get("/api/labs/<int:lab_id>/pdf")
def lab_pdf(lab_id):
    me = _me()
    denied = _deny(me, LAB_ROLES)
    if denied:
        return denied

    # only a finished result can be printed: a test that is still waiting is answered "not found", like a missing one
    sql = ("SELECT r.lab_request_id, r.requested_at, r.resulted_at, r.result_text, r.is_abnormal, t.name AS test, "
           "p.patient_code, p.full_name, p.date_of_birth, p.gender, " + DOCTOR_NAME + " AS doctor "
           "FROM lab_request r JOIN lab_test t ON t.lab_test_id = r.lab_test_id JOIN patient p ON p.patient_id = r.patient_id "
           "JOIN staff s ON s.staff_id = r.requested_by JOIN user_account du ON du.user_id = s.user_id "
           "WHERE r.lab_request_id = %s AND r.status = 'Result ready'")
    args = [lab_id]
    if me["role"] == "Doctor":                  # a doctor: only the tests that doctor requested
        sql += " AND s.user_id = %s"
        args.append(me["user_id"])
    elif me["role"] == "Patient":               # a patient: only their own results
        sql += " AND p.user_id = %s"
        args.append(me["user_id"])
    rows = query(sql, args)
    if not rows:
        return _not_found()
    r = rows[0]

    st = _styles()
    text = _txt(r["result_text"]).replace("\r\n", "\n").replace("\r", "\n").replace("\n", "<br/>")   # keep the lab's line breaks
    abnormal = bool(r["is_abnormal"])
    body = [Paragraph("Result", st["head"]), Spacer(1, 2 * mm), Paragraph(text or "-", st["text"])]
    who = [("Patient", r["full_name"]), ("Patient ID", r["patient_code"]), ("Date of birth", _day(r["date_of_birth"])),
           ("Gender", r["gender"] or ""), ("Test", r["test"]), ("Requested by", r["doctor"]),
           ("Requested", _stamp(r["requested_at"])), ("Result date", _stamp(r["resulted_at"])),
           ("Flag", "ABNORMAL - please discuss it with your doctor" if abnormal else "Not flagged as abnormal")]
    note = ("This result was marked abnormal by the laboratory. Your doctor will explain what it means."
            if abnormal else "A doctor reads this result together with the rest of the patient's health information.")
    data = _build("Laboratory result", "Lab request No.", lab_id, who, body, note)
    _log_view(me, "lab_request", lab_id)
    return _pdf_response(data, "Lab-Result-%d.pdf" % lab_id)


# ---------------------------------------------------------------- invoice
@bp.get("/api/billing/<int:inv_id>/pdf")
def invoice_pdf(inv_id):
    me = _me()
    denied = _deny(me, INVOICE_ROLES)
    if denied:
        return denied

    sql = ("SELECT b.invoice_id, b.invoice_no, b.status, b.total_cents, b.paid_cents, b.balance_cents, i.issued_at, "
           "p.patient_code, p.full_name FROM v_invoice_balance b JOIN invoice i ON i.invoice_id = b.invoice_id "
           "JOIN patient p ON p.patient_id = b.patient_id WHERE b.invoice_id = %s")
    args = [inv_id]
    if me["role"] == "Patient":                 # a patient: only their own invoices
        sql += " AND p.user_id = %s"
        args.append(me["user_id"])
    rows = query(sql, args)
    if not rows:
        return _not_found()
    r = rows[0]

    items = query("SELECT description, quantity, unit_price_cents FROM invoice_item WHERE invoice_id = %s ORDER BY item_id", (inv_id,))
    pays = query("SELECT amount_cents, method, paid_at FROM payment WHERE invoice_id = %s ORDER BY payment_id", (inv_id,))
    st = _styles()

    lines = [[i["description"], str(i["quantity"]), _money(i["unit_price_cents"]), _money(i["quantity"] * i["unit_price_cents"])] for i in items]
    body = [_table(["Description", "Qty", "Price", "Amount"], lines, [86 * mm, 16 * mm, 34 * mm, 34 * mm], right_cols=(1, 2, 3))]
    totals = Table([["Total", _money(r["total_cents"])], ["Paid", _money(r["paid_cents"])], ["Balance to pay", _money(r["balance_cents"])]],
                   colWidths=[136 * mm, 34 * mm], hAlign="RIGHT")
    totals.setStyle(TableStyle([("ALIGN", (1, 0), (1, -1), "RIGHT"), ("FONTNAME", (0, 2), (-1, 2), "Helvetica-Bold"),
                                ("LINEABOVE", (0, 2), (-1, 2), 0.6, LINE), ("FONTSIZE", (0, 0), (-1, -1), 10)]))
    body += [Spacer(1, 3 * mm), totals]
    if pays:
        body += [Spacer(1, 6 * mm), Paragraph("Payments received", st["head"]), Spacer(1, 2 * mm),
                 _table(["Date", "Method", "Amount"], [[_stamp(p["paid_at"]), p["method"], _money(p["amount_cents"])] for p in pays],
                        [50 * mm, 60 * mm, 60 * mm], right_cols=(2,))]

    who = [("Patient", r["full_name"]), ("Patient ID", r["patient_code"]), ("Invoice date", _stamp(r["issued_at"])), ("Status", r["status"])]
    note = "THIS INVOICE WAS CANCELLED (VOID). Nothing is to be paid." if r["status"] == "Void" else ""
    data = _build("Invoice", "Invoice No.", r["invoice_no"], who, body, note)
    _log_view(me, "invoice", inv_id)
    return _pdf_response(data, "Invoice-%s.pdf" % _file_part(r["invoice_no"]))
