"""Every button on a desk page must lead to a page that the same role may open.

A page lists the roles that may open it in <body data-roles="...">. If a desk links to a page that does not list
its role, the page sends the person back to the dashboard, and the button looks dead. This test finds that mistake.
It reads only the HTML files: no server and no database are needed.
"""
import re
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DESKS = {"pharmacy-desk.html": "Pharmacist", "billing-desk.html": "Billing", "lab-desk.html": "Lab",
         "reception.html": "Receptionist", "doctor.html": "Doctor", "admin.html": "Admin"}


def roles_of(page):
    m = re.search(r'<body[^>]*data-roles="([^"]*)"', (BASE / page).read_text(encoding="utf-8"))
    return m.group(1).split() if m else None          # None = the page has no role rule


class DeskLinks(unittest.TestCase):
    def test_every_desk_link_opens_for_that_role(self):
        problems = []
        for desk, role in DESKS.items():
            text = (BASE / desk).read_text(encoding="utf-8")
            targets = set(re.findall(r"""['"]([A-Za-z0-9_-]+\.html)(?:\?[^'"]*)?['"]""", text))
            for target in sorted(targets):
                if target == desk or not (BASE / target).is_file():
                    continue
                allowed = roles_of(target)
                if allowed is not None and role not in allowed:
                    problems.append("%s (%s) links to %s, which does not allow %s" % (desk, role, target, role))
        self.assertEqual(problems, [])


if __name__ == "__main__":
    unittest.main()
