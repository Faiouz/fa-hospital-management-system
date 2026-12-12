"""A free, simple version of the FA Assistant. It needs no API key and no internet.

main.py uses it when there is no API key (or when the AI service cannot be reached). It does not "think":
it looks for key words in the question and answers from hospital_info.txt and from the doctors in the database.
"""

import re

# Words people use -> the start of the specialty name in the database
SPECIALTY_WORDS = {
    "heart": "cardio", "cardiac": "cardio", "cardio": "cardio", "blood pressure": "cardio",
    "skin": "dermat", "rash": "dermat", "acne": "dermat", "dermat": "dermat",
    "bone": "orthop", "joint": "orthop", "fracture": "orthop", "knee": "orthop", "back pain": "orthop", "orthop": "orthop",
    "child": "paed", "kid": "paed", "baby": "paed", "paed": "paed", "pediatric": "paed",
    "pregnan": "obstet", "gynae": "obstet", "gynec": "obstet", "obstet": "obstet", "women": "obstet",
    "family doctor": "general", "general": "general", "fever": "general", "flu": "general", "cold": "general",
}

EMERGENCY_WORDS = ("emergency", "urgent", "chest pain", "can't breathe", "cannot breathe", "trouble breathing",
                   "heavy bleeding", "bleeding a lot", "stroke", "unconscious", "overdose", "suicid", "kill myself",
                   "hurt myself", "self-harm", "self harm")


def info_line(info, key):
    """The value of a line like 'Phone: +000 000 0000' in hospital_info.txt."""
    for line in info.splitlines():
        if line.lower().startswith(key.lower() + ":"):
            return line.split(":", 1)[1].strip()
    return ""


def describe(d):
    text = "%s: %s" % (d["name"], d["specialty"] or "doctor")
    if d["room"]:
        text += ", " + d["room"]
    text += ". Sees patients " + (", ".join(d["days"]) if d["days"] else "(working days not set yet)") + "."
    if d["leave"]:
        text += " On leave " + "; ".join(d["leave"]) + "."
    return text


def answer(text, doctors, info, first_name=""):
    t = " " + (text or "").lower().strip() + " "
    has = lambda *frags: any(f in t for f in frags)
    phone, email = info_line(info, "Phone"), info_line(info, "Email")
    visiting = info_line(info, "Visiting hours") or "10:00 - 20:00 daily."

    # 1. Safety first
    if has(*EMERGENCY_WORDS):
        return ("If this is an emergency, please go to the Emergency department now (open 24 hours, every day) "
                "or call your local emergency number. If you are thinking about harming yourself, please tell someone "
                "near you or call the emergency number right away. You do not have to be alone with this.")

    # 2. A doctor, by name or by what they treat
    matches = []
    for d in doctors:
        names = [w.strip(".,") for w in d["name"].lower().split() if len(w.strip(".,")) > 2 and w.lower() != "dr."]
        spec = (d["specialty"] or "").lower()
        by_name = any((" " + n + " ") in t or (" " + n + "?") in t or (" " + n + ",") in t for n in names)
        by_spec = any(stem in spec for word, stem in SPECIALTY_WORDS.items() if word in t) or (spec != "" and re.search(r"\b" + re.escape(spec) + r"\b", t) is not None)
        if by_name or by_spec:
            matches.append(d)
    if matches:
        return "\n".join(describe(d) for d in matches[:4]) + "\nYou can book on the Appointments page after you log in."
    asked_for_kind = any(word in t for word in SPECIALTY_WORDS)       # for example "skin" but nobody treats skin
    if asked_for_kind or has("doctor", " dr ", "specialist", "physician", "who works", "who can i see", "who can see"):
        if not doctors:
            return "I could not read the doctor list just now. Please look on the Doctors page."
        start = "I could not find a doctor for that. Here are all our doctors:\n" if asked_for_kind else "Our doctors:\n"
        return start + "\n".join("- " + describe(d) for d in doctors)

    # 3. Common topics
    if has("visit", "visitor"):
        return "Visiting hours: " + visiting
    if has("phone", "call you", "number", "email", "e-mail", "contact", "address", "reach", "where are you", "location"):
        out = "You can reach FA Hospital"
        if phone:
            out += " by phone on " + phone
        if email:
            out += (" or" if phone else "") + " by email at " + email
        return out + ". The Contact page has the rest."
    if has("opening", "open", "hours", "time"):
        return "Emergency care is open 24 hours, every day. Visiting hours: " + visiting
    if has("department", "service", "ward", "maternity", "laboratory", "pharmacy", "emergency department"):
        return info_line(info, "Departments") and ("Our departments: " + info_line(info, "Departments")) or \
               "Please see the Departments page."
    if has("book", "appointment", "cancel", "reschedule", "booking"):
        return ("To book: log in, open Appointments, choose the doctor and a day they work, then pick a free time. "
                "To cancel, open Booked visits and cancel the visit there.")
    if has("sign up", "signup", "register", "account", "log in", "login", "password", "forgot"):
        return ("Create an account on the Sign up page, then log in. If you forgot your password, please ask the "
                "reception desk or the Administrator to set a new one for you.")
    if has("lab", "blood test", "result"):
        return "Lab results are made by our laboratory team and your doctor will explain them to you at your visit."
    if has("medicine", "prescription", "tablet", "drug"):
        return "Prescriptions from your doctor are filled at our pharmacy. I cannot give advice about medicines or doses, please ask your doctor or pharmacist."
    if has("bill", "invoice", "pay", "price", "cost", "fee"):
        return "Bills are paid at the billing desk after your visit. They will tell you the amount and give you a receipt."
    if has("guide", "diabetes", "asthma", "depression", "cancer", "blood pressure"):
        return "Please open the Condition guides page. It explains the signs of each condition and when to get help."
    if has("hello", " hi ", " hey ", "good morning", "good afternoon", "good evening", "salam", "hola"):
        return "Hello%s! I can help with visiting hours, contact details, our doctors and how to book. What would you like to know?" % (
            (" " + first_name) if first_name else "")
    if has("thank", "thanks", "bye"):
        return "You are welcome! Take care."
    if has("who are you", "what can you do", "help"):
        return ("I am the FA Assistant. I can tell you about visiting hours, contact details, our departments and doctors "
                "(rooms and working days), and how to book. I am not a doctor, so I cannot diagnose or advise on medicine.")

    return ("I do not have that information. I can help with visiting hours, contact details, departments, our doctors "
            "and how to book. For anything else, please use the Contact page%s." % ((" or call " + phone) if phone else ""))
