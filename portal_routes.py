"""Patient portal: a patient reads THEIR OWN visits, lab results, prescriptions and invoices.

    GET /api/portal     role Patient only

There is no patient ID in the request. The server finds the patient record that belongs to the logged-in
account (patient.user_id), so a patient can never ask for somebody else's data.
What a patient does not receive: the doctor's private notes, other patients' data, staff details.
"""
from flask import Blueprint, jsonify

from booking_routes import _hhmm
from db import query
from patient_routes import _deny, _me

bp = Blueprint("portal_routes", __name__)

DOCTOR = "CONCAT('Dr. ', du.first_name, ' ', du.last_name)"
LIMIT = 100                                       # the newest 100 of each kind


def _day(v):
    return str(v)[:10] if v else ""


def _stamp(v):
    return str(v)[:16] if v else ""


@bp.get("/api/portal")
def portal():
    me = _me()
    denied = _deny(me, ("Patient",))
    if denied:
        return denied

    rows = query("SELECT patient_id, patient_code, full_name, date_of_birth, gender, blood_group, phone, email "
                 "FROM patient WHERE user_id = %s", (me["user_id"],))
    if not rows:                                   # an account that has no patient record yet
        return jsonify(ok=True, linked=False)
    p = rows[0]
    pid = p["patient_id"]

    visits = [{
        "code": r["record_code"], "date": _day(r["d"]), "time": _hhmm(r["t"]), "doctor": r["doctor"],
        "reason": r["reason"] or "", "diagnosis": r["diagnosis"] or "", "advice": r["treatment"] or "",
        "diagnosisCode": r.get("diagnosis_code") or "", "diagnosisTitle": r.get("diagnosis_title") or "",
        "vitals": {"systolic": r.get("systolic"), "diastolic": r.get("diastolic"), "weight": r.get("weight_kg"),
                   "temperature": r.get("temperature_c"), "pulse": r.get("pulse")},
        "followUp": _day(r["follow_up_date"]),
    } for r in query(
        "SELECT c.record_code, a.appointment_date AS d, a.appointment_time AS t, a.reason, c.diagnosis, c.diagnosis_code, dc.title AS diagnosis_title, c.treatment, "
        "c.follow_up_date, vs.systolic, vs.diastolic, vs.weight_kg, vs.temperature_c, vs.pulse, " + DOCTOR + " AS doctor FROM consultation c "
        "JOIN appointment a ON a.appointment_id = c.appointment_id "
        "JOIN staff s ON s.staff_id = a.doctor_id JOIN user_account du ON du.user_id = s.user_id "
        "LEFT JOIN diagnosis_code dc ON dc.code = c.diagnosis_code LEFT JOIN vital_sign vs ON vs.appointment_id = a.appointment_id "
        "WHERE a.patient_id = %s AND c.is_complete ORDER BY a.appointment_date DESC, a.appointment_time DESC LIMIT " + str(LIMIT), (pid,))]

    labs = []
    for r in query("SELECT lr.lab_request_id AS id, lt.name, lr.status, lr.is_abnormal, lr.result_text, lr.requested_at, lr.resulted_at "
                   "FROM lab_request lr JOIN lab_test lt ON lt.lab_test_id = lr.lab_test_id "
                   "WHERE lr.patient_id = %s ORDER BY lr.requested_at DESC LIMIT " + str(LIMIT), (pid,)):
        ready = r["status"] == "Result ready" and r["resulted_at"] is not None
        labs.append({"id": r["id"], "test": r["name"], "status": r["status"], "requested": _day(r["requested_at"]),
                     "resulted": _stamp(r["resulted_at"]) if ready else "",
                     "abnormal": bool(r["is_abnormal"]) if ready else False,
                     "result": (r["result_text"] or "") if ready else ""})        # a result is shown only when it is ready

    rx = query("SELECT p.prescription_id AS id, p.status, p.issued_at, p.dispensed_at, " + DOCTOR + " AS doctor FROM prescription p "
               "JOIN staff s ON s.staff_id = p.doctor_id JOIN user_account du ON du.user_id = s.user_id "
               "WHERE p.patient_id = %s ORDER BY p.issued_at DESC LIMIT " + str(LIMIT), (pid,))
    items = {}
    if rx:
        ids = [r["id"] for r in rx]
        for it in query("SELECT pi.prescription_id AS id, CONCAT(m.name, ' ', COALESCE(m.strength, '')) AS medicine, pi.dosage, "
                        "pi.duration_days, pi.quantity FROM prescription_item pi JOIN medication m ON m.medication_id = pi.medication_id "
                        "WHERE pi.prescription_id IN (" + ",".join(["%s"] * len(ids)) + ") ORDER BY pi.item_id", ids):
            items.setdefault(it["id"], []).append({"medicine": it["medicine"].strip(), "dosage": it["dosage"] or "",
                                                    "days": it["duration_days"], "quantity": it["quantity"]})
    prescriptions = [{"id": r["id"], "status": r["status"], "issued": _day(r["issued_at"]), "dispensed": _day(r["dispensed_at"]),
                      "doctor": r["doctor"], "items": items.get(r["id"], [])} for r in rx]

    inv = query("SELECT v.invoice_id AS id, v.invoice_no, v.status, v.total_cents, v.paid_cents, v.balance_cents, i.issued_at "
                "FROM v_invoice_balance v JOIN invoice i ON i.invoice_id = v.invoice_id "
                "WHERE v.patient_id = %s ORDER BY i.issued_at DESC LIMIT " + str(LIMIT), (pid,))
    lines = {}
    if inv:
        ids = [r["id"] for r in inv]
        for it in query("SELECT invoice_id AS id, description, quantity, unit_price_cents FROM invoice_item "
                        "WHERE invoice_id IN (" + ",".join(["%s"] * len(ids)) + ") ORDER BY item_id", ids):
            lines.setdefault(it["id"], []).append({"description": it["description"], "quantity": it["quantity"],
                                                    "unit": it["unit_price_cents"]})
    invoices = [{"id": r["id"], "no": r["invoice_no"], "status": r["status"], "issued": _day(r["issued_at"]), "total": int(r["total_cents"]),
                 "paid": int(r["paid_cents"]), "balance": int(r["balance_cents"]), "items": lines.get(r["id"], [])} for r in inv]

    return jsonify(ok=True, linked=True,
                   profile={"code": p["patient_code"], "name": p["full_name"], "dob": _day(p["date_of_birth"]),
                            "gender": p["gender"] or "", "blood": p["blood_group"] or "", "phone": p["phone"] or "", "email": p["email"] or ""},
                   visits=visits, labs=labs, prescriptions=prescriptions, invoices=invoices)
