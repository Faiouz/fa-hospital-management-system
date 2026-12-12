"""The booking pages must not hide a visit by comparing names.

The server already sends each person only the visits they may see: a patient their own (patient.user_id), a doctor their own.
A page that filtered again by "login name = patient name" hid the visits of any patient whose login name differs from the
name on the patient record. This test keeps that filter out of the pages. It reads only the HTML files.
"""
import re
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


class NoNameFilter(unittest.TestCase):
    def test_pages_do_not_filter_bookings_by_name(self):
        for page in ("bookings.html", "patient.html"):
            text = (BASE / page).read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"\.patient\s*===\s*\w+", text), page + " compares b.patient with a name")
            self.assertNotIn("b.doctor === 'Dr. '", text, page + " compares b.doctor with the login name")


class RescheduleIsConnected(unittest.TestCase):
    """The Reschedule button, the reschedule mode of the booking page and the call to the server must all exist."""
    def test_button_page_and_call(self):
        bookings = (BASE / "bookings.html").read_text(encoding="utf-8")
        appointments = (BASE / "appointments.html").read_text(encoding="utf-8")
        flow = (BASE / "static" / "flow.js").read_text(encoding="utf-8")
        self.assertIn("appointments.html?reschedule=", bookings)
        self.assertIn("qs.get('reschedule')", appointments)
        self.assertIn("HMS.bookings.reschedule(", appointments)
        self.assertIn("F.request('PUT', '/api/bookings/'", flow)
        self.assertIn("canMove", bookings)                         # only the Admin and the Patient get the Reschedule button
        self.assertIn("role === 'Admin' || role === 'Patient'", bookings)
        self.assertIn("lastBookableDay", appointments)             # the date picker stops 5 months ahead
        self.assertIn("canCancel", bookings)                      # the doctor's schedule page has no Reschedule or Cancel buttons


class ReceptionSeesEveryDoctor(unittest.TestCase):
    """Reception checks in the patients of every doctor. The 'Expected today' list, the No show button and the search tag must
    read the whole day (F.allVisits / F.bookedAll), not only the one doctor chosen in the drop-down (F.visits / F.booked)."""
    def test_reception_reads_the_whole_day(self):
        page = (BASE / "reception.html").read_text(encoding="utf-8")
        flow = (BASE / "static" / "flow.js").read_text(encoding="utf-8")
        self.assertIn("F.bookedAll = ", flow)
        self.assertIn("F.allVisits = ", flow)
        self.assertEqual(page.count("F.bookedAll()"), 2)          # the arrivals list and the No show button
        self.assertIn("F.allVisits()", page)                      # the patient search tag
        self.assertNotIn("F.booked()", page)
        self.assertNotIn("var day = F.visits();", page)


if __name__ == "__main__":
    unittest.main()
