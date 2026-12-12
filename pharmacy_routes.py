"""Pharmacy in the database (tables medication, prescription, prescription_item).

    GET    /api/pharmacy                   medicines and prescriptions (open ones and the last 7 days)  (Admin, Pharmacist, Doctor)
    POST   /api/pharmacy/meds              record a delivery: new medicine or more stock                (Pharmacist)
    DELETE /api/pharmacy/meds/<id>         remove a medicine that was never prescribed                  (Pharmacist)
    POST   /api/prescriptions              a doctor prescribes for the visit in the room                (Doctor)
    POST   /api/prescriptions/<id>/cancel  the doctor cancels a prescription not yet dispensed          (Doctor)
    POST   /api/prescriptions/<id>/dispense  hand the medicines over: stock goes down in the SAME transaction (Pharmacist)

A prescription that clashes with a patient allergy is refused once with a warning; the doctor can send it again with a written reason (audit_log RX_ALLERGY_OVERRIDE).
A doctor sees only their own prescriptions. The administrator can look but not change.
Every route checks the role on the server. Every change is written to audit_log (never notes or doses).
"""
import re
from datetime import date

import pymysql
from flask import Blueprint, jsonify, request

from booking_routes import DOCTOR_NAME
from db import query
from notification_routes import notify_role
from patient_routes import _deny, _me
from visit_routes import Refuse, _log, _transaction

bp = Blueprint("pharmacy_routes", __name__)

VIEW_ROLES = ("Admin", "Pharmacist", "Doctor")
STOCK_ROLES = ("Pharmacist",)
PRESCRIBE_ROLES = ("Doctor",)
MAX_ITEMS = 8
MAX_QTY = 999
STRENGTH_OK = re.compile(r"^[\w\s./%-]{1,30}$", re.UNICODE)
OVERRIDE_MIN, OVERRIDE_MAX = 5, 200      # length of the reason a doctor writes to prescribe despite an allergy warning


class AllergyWarning(Refuse):
    """The patient has an allergy that clashes with a medicine. Nothing is saved until the doctor gives a reason."""
    def __init__(self, clashes):
        super().__init__("Allergy warning: " + "; ".join("%s (patient allergy: %s)" % (c["medicine"], c["allergy"]) for c in clashes), 409)
        self.clashes = clashes


def find_clashes(allergies, meds, aliases):
    """Which medicines clash with which allergies. A teaching keyword check, not a real drug database.
    allergies: the patient's allergy texts; meds: [(name, strength)]; aliases: {medicine name in lower case: {allergy words}}."""
    out = []
    for name, strength in meds:
        words = {name.lower()} | aliases.get(name.lower(), set())
        for a in allergies:
            low = a.strip().lower()
            if len(low) >= 3 and any(w in low or low in w for w in words):
                out.append({"medicine": ("%s %s" % (name, strength)).strip(), "allergy": a.strip()})
                break                                     # one warning per medicine is enough
    return out


def _allergy_clashes(cur, patient_id, found):
    cur.execute("SELECT substance FROM allergy WHERE patient_id = %s", (patient_id,))
    allergies = [str(r.get("substance") or "") for r in cur.fetchall()]
    aliases = {}
    try:
        cur.execute("SELECT medication_name, allergen FROM medication_allergen")
        for r in cur.fetchall():
            if r.get("medication_name") and r.get("allergen"):
                aliases.setdefault(r["medication_name"].lower(), set()).add(r["allergen"].lower())
    except pymysql.err.ProgrammingError:
        pass         # 19_drug_allergy.sql was not run: the medicine's own name is still checked
    return find_clashes([a for a in allergies if a], [(m["name"], m["strength"]) for m in found.values()], aliases)


def _meds():
    return [{"id": m["medication_id"], "name": m["name"], "strength": m["strength"], "qty": m["stock_qty"],
             "max": m["max_stock"], "reorder": m["reorder_level"], "exp": m["expiry_date"].isoformat() if m["expiry_date"] else "9999-12-31",
             "price": m["unit_price_cents"]}
            for m in query("SELECT medication_id, name, strength, stock_qty, max_stock, reorder_level, expiry_date, unit_price_cents "
                           "FROM medication ORDER BY name, strength")]


def _rx(me):
    sql = ("SELECT r.prescription_id, r.status, r.issued_at, p.patient_id, p.patient_code, p.full_name, " + DOCTOR_NAME + " AS doctor "
           "FROM prescription r JOIN patient p ON p.patient_id = r.patient_id "
           "JOIN staff s ON s.staff_id = r.doctor_id JOIN user_account du ON du.user_id = s.user_id "
           "WHERE (r.status = 'Issued' OR r.issued_at >= NOW() - INTERVAL 7 DAY) ")
    args = []
    if me["role"] == "Doctor":
        sql += "AND s.user_id = %s "
        args.append(me["user_id"])
    rows = query(sql + "ORDER BY (r.status <> 'Issued'), r.issued_at DESC, r.prescription_id DESC", args)
    if not rows:
        return []
    ids = [r["prescription_id"] for r in rows]
    marks = ",".join(["%s"] * len(ids))
    items = {}
    for i in query("SELECT i.prescription_id, i.medication_id, i.dosage, i.duration_days, i.quantity, m.name, m.strength "
                   "FROM prescription_item i JOIN medication m ON m.medication_id = i.medication_id "
                   "WHERE i.prescription_id IN (" + marks + ") ORDER BY i.item_id", ids):
        items.setdefault(i["prescription_id"], []).append(
            {"medId": i["medication_id"], "med": i["name"] + " " + i["strength"], "name": i["name"], "dosage": i["dosage"],
             "days": i["duration_days"], "qty": i["quantity"]})
    allergies = {}
    for a in query("SELECT patient_id, substance FROM allergy WHERE patient_id IN (" + ",".join(["%s"] * len(rows)) + ")",
                   [r["patient_id"] for r in rows]):
        allergies.setdefault(a["patient_id"], []).append(a["substance"])
    out = []
    for r in rows:
        its = items.get(r["prescription_id"], [])
        subs = [s.lower() for s in allergies.get(r["patient_id"], [])]
        # simple warning: the medicine name and a recorded allergy contain each other. The pharmacist still reads the allergy list.
        hits = sorted({i["name"] for i in its for s in subs if s and (s in i["name"].lower() or i["name"].lower() in s)})
        out.append({"id": r["prescription_id"], "status": r["status"], "who": r["full_name"], "pid": r["patient_code"],
                    "doctor": r["doctor"], "issued": r["issued_at"].isoformat(timespec="minutes"), "items": its,
                    "allergies": allergies.get(r["patient_id"], []), "warn": hits})
    return out


def _answer(me, **extra):
    return jsonify(ok=True, meds=_meds(), rx=_rx(me), **extra)


def _fail(me, e):
    body = {"ok": False, "error": e.message}
    if e.errors:
        body["errors"] = e.errors
    if e.status in (404, 409) and me:
        body["meds"], body["rx"] = _meds(), _rx(me)
    return jsonify(body), e.status


def _staff(cur, me, table):
    cur.execute("SELECT s.staff_id FROM staff s JOIN " + table + " x ON x.staff_id = s.staff_id "
                "WHERE s.user_id = %s AND s.is_active", (me["user_id"],))
    row = cur.fetchone()
    if not row:
        raise Refuse("Your staff profile was not found.", 403)
    return row["staff_id"]


@bp.get("/api/pharmacy")
def pharmacy():
    me = _me()
    denied = _deny(me, VIEW_ROLES)
    if denied:
        return denied
    return _answer(me)


# ------------------------------------------------------------------------------ stock
def _whole(value, label, low, high=100000):
    v = str(value if value is not None else "").strip()
    if not v:
        return None, label + " is required."
    if not v.isdigit():
        return None, "Use whole numbers only."
    n = int(v)
    if n < low:
        return None, label + (" must be 0 or more." if low == 0 else " must be at least %d." % low)
    if n > high:
        return None, "That number is too large."
    return n, ""


@bp.post("/api/pharmacy/meds")
def add_med():
    me = _me()
    denied = _deny(me, STOCK_ROLES)
    if denied:
        return denied
    b = request.get_json(silent=True) or {}
    name = re.sub(r"\s+", " ", str(b.get("name") or "")).strip()
    strength = str(b.get("strength") or "").strip()
    qty, e_qty = _whole(b.get("qty"), "Quantity", 1)
    reorder, e_re = _whole(b.get("reorder"), "Reorder level", 0)
    exp = str(b.get("exp") or "").strip()
    errors = {}
    if len(name) < 2 or len(name) > 80:
        errors["name"] = "Medicine name must be 2 to 80 characters."
    if not strength:
        errors["strength"] = "Strength or form is required."
    elif not STRENGTH_OK.match(strength):
        errors["strength"] = "Use letters, numbers and units only."
    if e_qty:
        errors["qty"] = e_qty
    if e_re:
        errors["reorder"] = e_re
    try:
        exp_date = date.fromisoformat(exp)
        if exp_date <= date.today():
            errors["exp"] = "This medicine is already expired."
    except ValueError:
        exp_date = None
        errors["exp"] = "Choose the expiry date."
    if errors:
        return jsonify(ok=False, error="Please correct the highlighted fields.", errors=errors), 400
    try:
        with _transaction() as cur:
            cur.execute("SELECT medication_id, stock_qty, max_stock, expiry_date FROM medication "
                        "WHERE LOWER(name) = LOWER(%s) AND LOWER(strength) = LOWER(%s) FOR UPDATE", (name, strength))
            old = cur.fetchone()
            if old:
                new_qty = old["stock_qty"] + qty
                if new_qty > 100000:
                    raise Refuse("That would be more than 100000 in stock.", 400, {"qty": "That number is too large."})
                earliest = min(exp_date, old["expiry_date"]) if old["expiry_date"] else exp_date
                cur.execute("UPDATE medication SET stock_qty = %s, max_stock = %s, expiry_date = %s WHERE medication_id = %s",
                            (new_qty, max(old["max_stock"], new_qty), earliest, old["medication_id"]))
                _log(cur, me["user_id"], "STOCK_ADD", "medication", str(old["medication_id"]), "+%d" % qty)
                msg = "%d added to the existing %s %s. It now has %d." % (qty, name, strength, new_qty)
            else:
                cur.execute("INSERT INTO medication (name, strength, stock_qty, max_stock, reorder_level, expiry_date) "
                            "VALUES (%s, %s, %s, %s, %s, %s)", (name, strength, qty, qty, reorder, exp_date))
                _log(cur, me["user_id"], "MEDICINE_CREATE", "medication", str(cur.lastrowid), "%s %s +%d" % (name, strength, qty))
                msg = "%s %s added to stock." % (name, strength)
    except Refuse as e:
        return _fail(me, e)
    return _answer(me, message=msg)


@bp.delete("/api/pharmacy/meds/<int:med_id>")
def remove_med(med_id):
    me = _me()
    denied = _deny(me, STOCK_ROLES)
    if denied:
        return denied
    try:
        with _transaction() as cur:
            cur.execute("SELECT name, strength FROM medication WHERE medication_id = %s FOR UPDATE", (med_id,))
            m = cur.fetchone()
            if not m:
                raise Refuse("This medicine was already removed.", 404)
            cur.execute("SELECT COUNT(*) AS n FROM prescription_item WHERE medication_id = %s", (med_id,))
            if cur.fetchone()["n"]:
                raise Refuse("%s %s is on prescriptions, so it cannot be removed. Set it aside on the shelf instead." % (m["name"], m["strength"]))
            cur.execute("DELETE FROM medication WHERE medication_id = %s", (med_id,))
            _log(cur, me["user_id"], "MEDICINE_DELETE", "medication", str(med_id), "%s %s" % (m["name"], m["strength"]))
    except Refuse as e:
        return _fail(me, e)
    return _answer(me, message="%s %s was removed from stock." % (m["name"], m["strength"]))


# ------------------------------------------------------------------------------ prescriptions
@bp.post("/api/prescriptions")
def prescribe():
    me = _me()
    denied = _deny(me, PRESCRIBE_ROLES)
    if denied:
        return denied
    b = request.get_json(silent=True) or {}
    visit = str(b.get("visit") or "").strip()
    raw = b.get("items")
    if not isinstance(raw, list) or not raw:
        return jsonify(ok=False, error="Add at least one medicine.", errors={"items": "Add at least one medicine."}), 400
    if len(raw) > MAX_ITEMS:
        return jsonify(ok=False, error="At most %d medicines on one prescription." % MAX_ITEMS, errors={"items": "Too many medicines."}), 400
    items, seen = [], set()
    for n, it in enumerate(raw, 1):
        it = it if isinstance(it, dict) else {}
        try:
            med_id = int(it.get("medId"))
        except (TypeError, ValueError):
            med_id = 0
        dosage = str(it.get("dosage") or "").strip()
        qty, e_qty = _whole(it.get("qty"), "Quantity", 1, MAX_QTY)
        days_raw = str(it.get("days") if it.get("days") is not None else "").strip()
        days = None
        if days_raw:
            days, e_days = _whole(days_raw, "Days", 1, 365)
        else:
            e_days = ""
        problem = ("Choose a medicine." if med_id < 1 else "" if med_id not in seen else "This medicine is listed twice.") \
            or ("Write the dose, for example 1 tablet, 3 times a day." if len(dosage) < 3 else "")\
            or ("The dose is too long (80 characters at most)." if len(dosage) > 80 else "") or e_qty or e_days
        if problem:
            return jsonify(ok=False, error="Medicine %d: %s" % (n, problem), errors={"items": problem}), 400
        seen.add(med_id)
        items.append((med_id, dosage, days, qty))
    ov = b.get("override")
    reason = str(ov.get("reason") or "").strip() if isinstance(ov, dict) else ""
    if ov is not None and not (OVERRIDE_MIN <= len(reason) <= OVERRIDE_MAX):
        return jsonify(ok=False, error="Write the reason for prescribing despite the allergy (%d to %d characters)." % (OVERRIDE_MIN, OVERRIDE_MAX),
                       errors={"items": "Reason needed."}), 400
    try:
        with _transaction() as cur:
            doctor = _staff(cur, me, "doctor")
            cur.execute("SELECT a.appointment_id, a.appointment_date, a.status, a.doctor_id, p.patient_id, p.patient_code, p.full_name "
                        "FROM appointment a JOIN patient p ON p.patient_id = a.patient_id WHERE a.appointment_code = %s FOR UPDATE", (visit,))
            v = cur.fetchone()
            if not v or v["doctor_id"] != doctor:
                raise Refuse("This visit no longer exists.", 404)
            if v["appointment_date"] != date.today() or v["status"] not in ("In consultation", "Completed"):
                raise Refuse("A prescription can only be written for a visit that is open or finished today.")
            cur.execute("SELECT MAX(consultation_id) AS c FROM consultation WHERE appointment_id = %s", (v["appointment_id"],))
            cid = cur.fetchone()["c"]
            if not cid:
                raise Refuse("This visit has no consultation record yet.")
            marks = ",".join(["%s"] * len(items))
            cur.execute("SELECT medication_id, name, strength, expiry_date FROM medication WHERE medication_id IN (" + marks + ")",
                        [i[0] for i in items])
            found = {m["medication_id"]: m for m in cur.fetchall()}
            for med_id, _d, _x, _q in items:
                m = found.get(med_id)
                if not m:
                    raise Refuse("One of the medicines no longer exists in the pharmacy.", 409)
                if m["expiry_date"] and m["expiry_date"] < date.today():
                    raise Refuse("%s %s is expired and cannot be prescribed." % (m["name"], m["strength"]), 400, {"items": "Expired medicine."})
            clashes = _allergy_clashes(cur, v["patient_id"], found)
            if clashes and not reason:
                raise AllergyWarning(clashes)             # nothing is saved and nobody is notified
            cur.execute("INSERT INTO prescription (consultation_id, patient_id, doctor_id, status) VALUES (%s, %s, %s, 'Issued')",
                        (cid, v["patient_id"], doctor))
            rx_id = cur.lastrowid
            cur.executemany("INSERT INTO prescription_item (prescription_id, medication_id, dosage, duration_days, quantity) "
                            "VALUES (%s, %s, %s, %s, %s)", [(rx_id,) + i for i in items])
            _log(cur, me["user_id"], "RX_CREATE", "prescription", str(rx_id), "%s %d medicine(s)" % (v["patient_code"], len(items)))
            if clashes:
                _log(cur, me["user_id"], "RX_ALLERGY_OVERRIDE", "prescription", str(rx_id),
                     ("%s %s | %s" % (v["patient_code"], ", ".join(c["medicine"] + " vs " + c["allergy"] for c in clashes), reason))[:255])
            # tell the pharmacists (the bell icon): a new prescription is waiting
            notify_role(cur, "Pharmacist", "new_rx", "New prescription for %s (%s): %d medicine(s)%s" % (
                        v["full_name"], v["patient_code"], len(items), " - allergy warning overridden" if clashes else ""),
                        "pharmacy-desk.html")
    except AllergyWarning as e:
        return jsonify(ok=False, error=e.message, errors={"items": e.message}, allergy=e.clashes), e.status
    except Refuse as e:
        return _fail(me, e)
    return _answer(me, id=rx_id)


def _lock_rx(cur, rx_id):
    cur.execute("SELECT r.prescription_id, r.status, r.patient_id, s.user_id AS doctor_user, p.patient_code "
                "FROM prescription r JOIN staff s ON s.staff_id = r.doctor_id JOIN patient p ON p.patient_id = r.patient_id "
                "WHERE r.prescription_id = %s FOR UPDATE", (rx_id,))
    r = cur.fetchone()
    if not r:
        raise Refuse("This prescription no longer exists.", 404)
    return r


@bp.post("/api/prescriptions/<int:rx_id>/cancel")
def cancel(rx_id):
    me = _me()
    denied = _deny(me, PRESCRIBE_ROLES)
    if denied:
        return denied
    try:
        with _transaction() as cur:
            r = _lock_rx(cur, rx_id)
            if r["doctor_user"] != me["user_id"]:
                raise Refuse("This prescription no longer exists.", 404)
            if r["status"] != "Issued":
                raise Refuse("This prescription was already dispensed or cancelled. The list was refreshed.")
            cur.execute("UPDATE prescription SET status = 'Cancelled' WHERE prescription_id = %s", (rx_id,))
            _log(cur, me["user_id"], "RX_CANCEL", "prescription", str(rx_id), r["patient_code"])
    except Refuse as e:
        return _fail(me, e)
    return _answer(me)


@bp.post("/api/prescriptions/<int:rx_id>/dispense")
def dispense(rx_id):
    me = _me()
    denied = _deny(me, STOCK_ROLES)
    if denied:
        return denied
    try:
        with _transaction() as cur:
            pharmacist = _staff(cur, me, "pharmacist")
            r = _lock_rx(cur, rx_id)
            if r["status"] != "Issued":
                raise Refuse("This prescription was already dispensed or cancelled. The list was refreshed.")
            # lock the medicines in a fixed order, so two pharmacists never wait for each other in a circle
            cur.execute("SELECT i.medication_id, i.quantity, m.name, m.strength, m.stock_qty, m.expiry_date "
                        "FROM prescription_item i JOIN medication m ON m.medication_id = i.medication_id "
                        "WHERE i.prescription_id = %s ORDER BY i.medication_id FOR UPDATE", (rx_id,))
            lines = cur.fetchall()
            if not lines:
                raise Refuse("This prescription has no medicines.")
            for l in lines:
                label = "%s %s" % (l["name"], l["strength"])
                if l["expiry_date"] and l["expiry_date"] < date.today():
                    raise Refuse(label + " is expired. Nothing was dispensed.")
                if l["stock_qty"] < l["quantity"]:
                    raise Refuse("Not enough %s: %d needed, %d in stock. Nothing was dispensed." % (label, l["quantity"], l["stock_qty"]))
            for l in lines:
                cur.execute("UPDATE medication SET stock_qty = stock_qty - %s WHERE medication_id = %s", (l["quantity"], l["medication_id"]))
            cur.execute("UPDATE prescription SET status = 'Dispensed', dispensed_by = %s, dispensed_at = NOW() WHERE prescription_id = %s",
                        (pharmacist, rx_id))
            _log(cur, me["user_id"], "RX_DISPENSE", "prescription", str(rx_id), "%s %d medicine(s)" % (r["patient_code"], len(lines)))
    except Refuse as e:
        return _fail(me, e)
    return _answer(me, message="Dispensed. The stock was reduced.")
