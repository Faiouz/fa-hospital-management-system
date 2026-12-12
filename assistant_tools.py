"""The tools the FA Assistant can use (the "hands" of the AI).

The AI model never touches the database. It can only ask for one of the tools below by name; this file runs the tool
on the server, as the logged-in person, and gives the result back to the model.

Safety rules (do not remove them):
  * Who the person is comes from the login session (the `me` argument), never from anything the AI or the browser says.
  * A patient's records are read through the same code as the portal page (portal_routes.portal), so the assistant can
    never show more than the portal shows, and never another patient's data.
  * The assistant NEVER books or cancels by itself. A booking tool only CHECKS the rules and returns a proposal; the
    person must press the Confirm button in the chat, and that button calls the normal booking route (with all its rules).
  * Notes are small and stored per account; the person can ask to see or delete them.
"""
import json
from datetime import date, datetime, timedelta

from booking_routes import (DOCTOR_NAME, JOINS, SLOT_MINUTES, _Refuse, _check_slot, _hhmm, _minutes, _my_patient,
                            list_bookings)
from db import execute, query
from leave_check import on_leave
from portal_routes import portal

MAX_NOTES = 30
NOTE_LEN = 300
RECORD_SECTIONS = ("visits", "labs", "prescriptions", "invoices")
PER_SECTION = 8                                    # newest items of each kind sent to the model (keeps answers fast and cheap)

# ------------------------------------------------------------------------------------------------ definitions
# These descriptions are what the AI reads to decide when to use a tool, so they are written for the AI.
TOOLS = [
    {"name": "search_doctors",
     "description": "Find FA Hospital doctors by specialty (e.g. cardiology) and/or name. Returns name, specialty, room, working weekdays and any coming leave. Use it for 'which doctor...', 'who treats...', 'does Dr X work on Monday'.",
     "input_schema": {"type": "object", "properties": {
         "specialty": {"type": "string", "description": "Specialty word, e.g. cardiology, paediatrics. Optional."},
         "name": {"type": "string", "description": "Part of the doctor's name. Optional."}}}},
    {"name": "get_free_slots",
     "description": "List the free appointment times of one doctor on one date (YYYY-MM-DD). Use it before proposing a booking.",
     "input_schema": {"type": "object", "properties": {
         "doctor": {"type": "string", "description": "Doctor name, e.g. 'Dr. Sara Ali' or just 'Sara Ali'."},
         "date": {"type": "string", "description": "Date as YYYY-MM-DD."}}, "required": ["doctor", "date"]}},
    {"name": "get_my_appointments",
     "description": "The logged-in person's own upcoming booked visits (patients) or their own upcoming schedule (doctors).",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_my_records",
     "description": "A PATIENT's own medical-portal data: visits (with doctor's diagnosis and advice), lab results, prescriptions or invoices. Only for patient accounts, only their own data. Newest items first.",
     "input_schema": {"type": "object", "properties": {
         "section": {"type": "string", "enum": list(RECORD_SECTIONS)}}, "required": ["section"]}},
    {"name": "save_note",
     "description": "Remember a short fact or preference about this person for future chats (e.g. 'prefers morning appointments', 'speaks Arabic', 'wants reminders about Dr. Ali'). Only when the person asks you to remember something or states a clear lasting preference. Never store passwords, ID numbers or card numbers.",
     "input_schema": {"type": "object", "properties": {"note": {"type": "string", "description": "One short sentence."}}, "required": ["note"]}},
    {"name": "get_notes",
     "description": "Read the notes saved earlier about this person.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "delete_note",
     "description": "Delete one saved note by its id (from get_notes). Use when the person asks you to forget something.",
     "input_schema": {"type": "object", "properties": {"note_id": {"type": "integer"}}, "required": ["note_id"]}},
    {"name": "propose_booking",
     "description": "Prepare a new appointment for the logged-in PATIENT. This does NOT book it: it checks the rules and shows the person a Confirm button. Call get_free_slots first. After calling it, tell the person to press Confirm.",
     "input_schema": {"type": "object", "properties": {
         "doctor": {"type": "string"}, "date": {"type": "string", "description": "YYYY-MM-DD"},
         "time": {"type": "string", "description": "HH:MM, 24-hour"}, "reason": {"type": "string", "description": "Short reason for the visit. Optional."}},
         "required": ["doctor", "date", "time"]}},
    {"name": "propose_reschedule",
     "description": "Prepare moving one of the patient's booked visits (code like AP-1005, from get_my_appointments) to a new doctor/date/time. Shows a Confirm button; does not move it by itself.",
     "input_schema": {"type": "object", "properties": {
         "code": {"type": "string"}, "doctor": {"type": "string"}, "date": {"type": "string"}, "time": {"type": "string"}},
         "required": ["code", "doctor", "date", "time"]}},
    {"name": "propose_cancel",
     "description": "Prepare cancelling one of the patient's booked visits (code like AP-1005). Shows a Confirm button; does not cancel by itself.",
     "input_schema": {"type": "object", "properties": {"code": {"type": "string"}}, "required": ["code"]}},
]
# Which tools each account type may use. Anything not listed here is refused, whatever the AI asks for.
ALLOWED = {
    "Patient": {t["name"] for t in TOOLS},
    "Doctor": {"search_doctors", "get_free_slots", "get_my_appointments", "save_note", "get_notes", "delete_note"},
    "default": {"search_doctors", "get_free_slots", "save_note", "get_notes", "delete_note"},
}


class ToolError(Exception):
    """A normal, explainable failure. The message goes back to the AI, which explains it to the person."""


# ------------------------------------------------------------------------------------------------ helpers
def _find_doctor(text):
    text = " ".join(str(text or "").replace("Dr.", "").replace("Dr ", "").split()).strip()
    if len(text) < 2:
        raise ToolError("Tell me which doctor (use search_doctors to find the name).")
    rows = query("SELECT s.staff_id, " + DOCTOR_NAME + " AS name FROM doctor d JOIN staff s ON s.staff_id = d.staff_id "
                 "JOIN user_account du ON du.user_id = s.user_id WHERE s.is_active AND du.is_active "
                 "AND CONCAT(du.first_name, ' ', du.last_name) LIKE %s ORDER BY du.last_name", ("%" + text + "%",))
    if not rows:
        raise ToolError("No doctor matches '%s'. Use search_doctors to see the real names." % text)
    if len(rows) > 1:
        raise ToolError("More than one doctor matches: " + ", ".join(r["name"] for r in rows) + ". Ask the person which one.")
    return rows[0]


def _day(text):
    try:
        d = date.fromisoformat(str(text or ""))
    except ValueError:
        raise ToolError("The date must look like 2026-11-24.")
    if d < date.today():
        raise ToolError("That date is in the past.")
    return d


def _fmt(d):
    return d.strftime("%a %d %b %Y")


def _my_pat_or_fail(me):
    pat = _my_patient(me) if me["role"] == "Patient" else None
    if not pat:
        raise ToolError("Only a patient account with a patient record can do this. Staff use the Reception pages.")
    return pat


def _json_of(response):
    """portal() and list_bookings() return a Flask response; (response, status) when they refuse."""
    status = 200
    if isinstance(response, tuple):
        response, status = response[0], response[1]
    return response.get_json() or {}, status


# ------------------------------------------------------------------------------------------------ tools
def search_doctors(me, args, ctx):
    show_leave = me.get("role") in ("Admin", "Receptionist")
    spec, name = str(args.get("specialty") or "").lower().strip(), str(args.get("name") or "").lower().strip()
    out = []
    for d in ctx["doctors"]():
        if spec and spec[:5] not in d["specialty"].lower():
            continue
        if name and name.replace("dr.", "").strip() not in d["name"].lower():
            continue
        out.append(d if show_leave else {k: v for k, v in d.items() if k != "leave"})
    return {"doctors": out[:15], "count": len(out)}


def get_free_slots(me, args, ctx):
    doc, day = _find_doctor(args.get("doctor")), _day(args.get("date"))
    if on_leave(doc["staff_id"], day):
        return {"doctor": doc["name"], "date": str(day), "free": [], "note": "The doctor is on leave that day."}
    shifts = query("SELECT start_time, end_time FROM doctor_schedule WHERE doctor_id = %s AND weekday = %s",
                   (doc["staff_id"], day.isoweekday()))
    if not shifts:
        return {"doctor": doc["name"], "date": str(day), "free": [], "note": "The doctor does not see patients on " + day.strftime("%A") + "s."}
    taken = {_hhmm(r["t"]) for r in query(
        "SELECT appointment_time AS t FROM appointment WHERE doctor_id = %s AND appointment_date = %s AND status NOT IN ('Cancelled','No show')",
        (doc["staff_id"], day))}
    now = datetime.now()
    free = []
    for s in shifts:
        t, end = _minutes(_hhmm(s["start_time"])), _minutes(_hhmm(s["end_time"]))
        while t < end:
            hhmm = "%02d:%02d" % (t // 60, t % 60)
            if hhmm not in taken and not (day == now.date() and t <= now.hour * 60 + now.minute):
                free.append(hhmm)
            t += SLOT_MINUTES
    return {"doctor": doc["name"], "date": str(day), "weekday": day.strftime("%A"), "free": free[:40]}


def get_my_appointments(me, args, ctx):
    data, status = _json_of(list_bookings())
    if status != 200 or not data.get("ok"):
        raise ToolError("Could not read the appointments.")
    # a doctor sees their own patients' names here, exactly like on the booking page; "busy" (everyone's slots) is not passed on
    return {"appointments": data.get("bookings", [])[:20]}


def get_my_records(me, args, ctx):
    section = args.get("section")
    if section not in RECORD_SECTIONS:
        raise ToolError("section must be one of: " + ", ".join(RECORD_SECTIONS))
    data, status = _json_of(portal())
    if status != 200:
        raise ToolError("Only patient accounts have records.")
    if not data.get("linked"):
        raise ToolError("This account has no patient record yet. Reception can create it.")
    items = data.get(section, [])
    try:                                              # every read of medical records through the assistant is written to the audit log
        execute("INSERT INTO audit_log (user_id, action, table_name, record_id, details) VALUES (%s, 'ASSISTANT_READ_RECORDS', 'portal', %s, %s)",
                (me["user_id"], section, "patient read own %s through FA Assistant" % section))
    except Exception as e:
        print("FA Assistant: audit log failed:", e)
    return {section: items[:PER_SECTION], "shown": min(len(items), PER_SECTION), "total": len(items),
            "money_note": "Invoice amounts are in cents." if section == "invoices" else ""}


def save_note(me, args, ctx):
    note = " ".join(str(args.get("note") or "").split())[:NOTE_LEN]
    if len(note) < 3:
        raise ToolError("The note is empty.")
    if query("SELECT COUNT(*) AS n FROM assistant_note WHERE user_id = %s", (me["user_id"],))[0]["n"] >= MAX_NOTES:
        raise ToolError("There are already %d notes. Ask the person which one to delete." % MAX_NOTES)
    nid = execute("INSERT INTO assistant_note (user_id, note) VALUES (%s, %s)", (me["user_id"], note))
    return {"saved": True, "note_id": nid}


def get_notes(me, args, ctx):
    return {"notes": [{"note_id": r["note_id"], "note": r["note"], "saved": str(r["created_at"])[:10]} for r in query(
        "SELECT note_id, note, created_at FROM assistant_note WHERE user_id = %s ORDER BY note_id", (me["user_id"],))]}


def delete_note(me, args, ctx):
    try:
        nid = int(args.get("note_id"))
    except (TypeError, ValueError):
        raise ToolError("note_id must be a number.")
    execute("DELETE FROM assistant_note WHERE note_id = %s AND user_id = %s", (nid, me["user_id"]))    # only the person's own note
    return {"deleted": True}


def _action(ctx, label, method, url, body):
    ctx["actions"].append({"label": label, "method": method, "url": url, "body": body})


def propose_booking(me, args, ctx):
    pat = _my_pat_or_fail(me)
    body = {"doctor": _find_doctor(args.get("doctor"))["name"], "date": str(args.get("date") or ""),
            "time": str(args.get("time") or ""), "reason": str(args.get("reason") or "")[:200]}
    try:
        doctor, day, clock = _check_slot(body, pat)               # the very same rules as the booking page
    except _Refuse as e:
        raise ToolError(e.message)
    _action(ctx, "Book %s, %s at %s" % (doctor["name"], _fmt(day), clock[:5]), "POST", "/api/bookings", body)
    return {"status": "waiting_for_person_to_press_Confirm", "summary": "%s on %s at %s" % (doctor["name"], _fmt(day), clock[:5])}


def _own_booked(me, code):
    code = str(code or "").strip()[:12]
    rows = query("SELECT a.appointment_code, a.status, a.appointment_date AS d, a.appointment_time AS t, " + DOCTOR_NAME + " AS doctor " + JOINS +
                 "WHERE a.appointment_code = %s AND p.user_id = %s", (code, me["user_id"]))
    if not rows:
        raise ToolError("No visit %s found for this person." % code)
    if rows[0]["status"] != "Booked":
        raise ToolError("Visit %s is '%s', so it cannot be changed." % (code, rows[0]["status"]))
    return code, rows[0]


def propose_cancel(me, args, ctx):
    _my_pat_or_fail(me)
    code, old = _own_booked(me, args.get("code"))
    desc = "%s with %s on %s at %s" % (code, old["doctor"], _fmt(old["d"]), _hhmm(old["t"]))
    _action(ctx, "Cancel " + desc, "DELETE", "/api/bookings/" + code, None)
    return {"status": "waiting_for_person_to_press_Confirm", "summary": "cancel " + desc}


def propose_reschedule(me, args, ctx):
    pat = _my_pat_or_fail(me)
    code, old = _own_booked(me, args.get("code"))
    body = {"doctor": _find_doctor(args.get("doctor"))["name"], "date": str(args.get("date") or ""), "time": str(args.get("time") or "")}
    appt = query("SELECT appointment_id FROM appointment WHERE appointment_code = %s", (code,))[0]
    try:
        doctor, day, clock = _check_slot(body, pat, skip_id=appt["appointment_id"])
    except _Refuse as e:
        raise ToolError(e.message)
    _action(ctx, "Move %s to %s, %s at %s" % (code, doctor["name"], _fmt(day), clock[:5]), "PUT", "/api/bookings/" + code, body)
    return {"status": "waiting_for_person_to_press_Confirm", "summary": "move %s to %s on %s at %s" % (code, doctor["name"], _fmt(day), clock[:5])}


FUNCS = {f.__name__: f for f in (search_doctors, get_free_slots, get_my_appointments, get_my_records, save_note, get_notes,
                                 delete_note, propose_booking, propose_reschedule, propose_cancel)}


def tools_for(me):
    names = ALLOWED.get(me.get("role"), ALLOWED["default"])
    return [t for t in TOOLS if t["name"] in names]


def run_tool(name, args, me, ctx):
    """Runs one tool for `me`. Always returns (json_text, is_error). Never raises: a failure is information for the AI."""
    if name not in ALLOWED.get(me.get("role"), ALLOWED["default"]) or name not in FUNCS:
        return json.dumps({"error": "This tool is not available for this account."}), True
    try:
        result = FUNCS[name](me, args if isinstance(args, dict) else {}, ctx)
        return json.dumps(result, ensure_ascii=False, default=str)[:6000], False
    except ToolError as e:
        return json.dumps({"error": str(e)}, ensure_ascii=False), True
    except Exception as e:                                   # a bug or a database problem: log it, give the AI a neutral message
        print("FA Assistant tool %s failed: %r" % (name, e))
        return json.dumps({"error": "That information is not available right now."}), True


# ------------------------------------------------------------------------------------------------ saved chat history
KEEP_MESSAGES = 100


def load_history(user_id, limit=12):
    rows = query("SELECT role, content FROM chat_message WHERE user_id = %s ORDER BY message_id DESC LIMIT %s", (user_id, int(limit)))
    return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]


def save_message(user_id, role, content):
    execute("INSERT INTO chat_message (user_id, role, content) VALUES (%s, %s, %s)", (user_id, role, str(content)[:4000]))
    old = query("SELECT message_id FROM chat_message WHERE user_id = %s ORDER BY message_id DESC LIMIT 1 OFFSET %s", (user_id, KEEP_MESSAGES))
    if old:
        execute("DELETE FROM chat_message WHERE user_id = %s AND message_id <= %s", (user_id, old[0]["message_id"]))


def clear_history(user_id):
    execute("DELETE FROM chat_message WHERE user_id = %s", (user_id,))


def notes_text(user_id):
    """The saved notes as one text block for the system prompt (empty text when there are none or the table is missing)."""
    try:
        rows = query("SELECT note_id, note FROM assistant_note WHERE user_id = %s ORDER BY note_id LIMIT %s", (user_id, MAX_NOTES))
    except Exception:
        return ""
    return "\n".join("- (id %d) %s" % (r["note_id"], r["note"]) for r in rows)


# ------------------------------------------------------------------------------------------------ emergencies
# Fixed answers for clear emergency phrases. They do not depend on the AI, so they cannot be talked around and are instant.
SELF_HARM = ("suicid", "kill myself", "end my life", "want to die", "hurt myself", "self-harm", "self harm", "harm myself")
ACUTE = ("chest pain", "can't breathe", "cannot breathe", "can not breathe", "heavy bleeding", "bleeding heavily", "overdose", "unconscious")


def crisis_reply(text, phone=""):
    t = str(text or "").lower().replace("\u2019", "'")
    call = " You can also call the hospital on %s." % phone if phone else ""
    if any(w in t for w in SELF_HARM):
        return ("I'm really sorry you are feeling this way, and I'm glad you told me. You deserve support right now. "
                "Please call your local emergency number or a crisis line now, or go to the Emergency department, which is open 24 hours. "
                "If you can, tell someone near you (a friend, a family member) so you are not alone." + call)
    if any(w in t for w in ACUTE):
        return ("This could be an emergency. Please call your local emergency number now or go to the Emergency department, "
                "which is open 24 hours. Do not wait for an appointment." + call)
    return ""
