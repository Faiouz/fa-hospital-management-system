"""Is a doctor on leave on a given day? Used by the booking route so nobody can book a doctor who is away."""
from db import query


def on_leave(doctor_staff_id, day):
    """day is a date or an ISO string 2026-11-24. Returns True when a leave covers it."""
    rows = query("SELECT 1 FROM doctor_leave WHERE doctor_id = %s AND %s BETWEEN start_date AND end_date LIMIT 1", (doctor_staff_id, str(day)))
    return bool(rows)
