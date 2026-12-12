# FA Hospital Management System

A full-stack web application for a hospital clinic, with an AI assistant: patient registration, appointments, doctor consultations, laboratory, pharmacy, billing and staff management.

Student project (Software Engineering, Nanchang University).

**Tech stack:** Python 3 + Flask (server), MariaDB (database), HTML / CSS / JavaScript (pages).

## Screenshots

| Home page | Patient dashboard |
|---|---|
| ![Home page](docs/screenshots/home.png) | ![Patient dashboard](docs/screenshots/patient-dashboard.png) |

| Doctor consultation (vitals) | Clinical notes and previous visits |
|---|---|
| ![Consultation](docs/screenshots/consultation.png) | ![Clinical notes](docs/screenshots/consultation-notes.png) |

| Prescription and attachments | AI assistant |
|---|---|
| ![Prescription](docs/screenshots/prescription.png) | ![AI assistant](docs/screenshots/assistant.png) |

| Pharmacy desk (dispensing) | Pharmacy stock levels |
|---|---|
| ![Pharmacy desk](docs/screenshots/pharmacy.png) | ![Pharmacy stock](docs/screenshots/pharmacy-stock.png) |

## Features

- **Roles:** patient portal, doctor, receptionist, laboratory technician, pharmacist, billing, administrator. Each role has its own desk and permissions.
- **Clinic workflow:** patient registration, appointment booking and rescheduling, queue, doctor consultation (vitals, diagnosis codes, prescriptions).
- **Laboratory:** test requests, results with automatic reference ranges (Low / Normal / High / Critical).
- **Pharmacy:** prescriptions, dispensing, drug-allergy warning with a recorded override reason.
- **Billing:** invoices and payments (money stored in cents, database transactions).
- **Staff:** staff management and leave (doctor leave blocks bookings).
- **PDF documents:** prescription, lab result, invoice.
- **Audit log:** admin page with filters and CSV download.
- **Notifications:** bell icon (lab result ready, new test request, new prescription).
- **AI assistant:** Claude with tools; it can look up doctors and free times, read the patient's own records, and prepare bookings that the person must confirm.
- **Interface:** English, Arabic and Chinese; dark mode.

## 1. What you need

- Python 3.10 or newer
- MariaDB 10.4 or newer (for example from XAMPP) and MySQL Workbench
- PyCharm (or another editor)

## 2. Install and start (first time)

1. Open the project folder in PyCharm and create the virtual environment (`.venv`).
2. Install the libraries: `pip install -r requirements.txt`
3. Create the database. In Workbench, connected as **root**, run these files from the `database` folder, **in this order**:

   `01_schema.sql`, `02_seed.sql`, `04_app_user.sql`, `06_schedule.sql`, `08_lab_pharmacy_patch.sql`, `11_staff_leave.sql`, `14_rate_event.sql`, `15_password_reset.sql`, `16_vitals_diagnosis_codes.sql`, `17_assistant.sql`, `18_notifications.sql`, `19_drug_allergy.sql`, `20_lab_reference_ranges.sql`, `21_staff_leave_all.sql`

   Before running `04_app_user.sql`, replace `CHANGE_ME_STRONG_PASSWORD` in it with your own long password.
4. Create a file `db_password.txt` next to `main.py`. It contains only that password, on one line, no quotes.
5. Check the connection: run `test_db.py`. It must end with "All good. The database is connected."
6. Run `main.py`. The browser opens at http://127.0.0.1:5001/

Optional: `database/optional/07_reset_today.sql` puts today's visits back to "Booked" for a new demo. The files in `database/checks` only read data and are used after testing a module.

## 3. Demo accounts

Start the app with the environment variable `FA_DEMO=1` (PyCharm: Run > Edit Configurations > Environment variables). The login page then shows the demo accounts and their password. Without it the demo box stays hidden.

## 4. Settings (environment variables)

| Variable | What it does |
|---|---|
| `FA_DB_PASSWORD` | database password (instead of the file `db_password.txt`) |
| `FA_DB_HOST`, `FA_DB_PORT`, `FA_DB_NAME`, `FA_DB_USER` | database address, default 127.0.0.1, 3306, fa_hospital, fa_app |
| `FA_SECRET_KEY` | key that signs the login cookie (otherwise made once in `.fa_secret_key`) |
| `FA_DEMO=1` | show the demo accounts on the login page |
| `FA_HTTPS=1` | use when the site runs on https (secure cookie, HSTS header) |
| `FA_PROXY_HOPS=1` | use behind a trusted proxy such as nginx, so the real visitor address is read |
| `FA_BASE_URL` | public address used in password reset links (default http://127.0.0.1:5001) |
| `FA_SMTP_HOST`, `FA_SMTP_PORT`, `FA_SMTP_USER`, `FA_SMTP_PASSWORD`, `FA_SMTP_FROM` | email sending; without them the reset email is printed in the Run window |
| `ANTHROPIC_API_KEY` or `api_key.txt` | key for the assistant chat (without it, a simple free fallback answers) |
| `FA_CSP_OFF=1` | switch the Content-Security-Policy off (only to find out if it breaks a page) |

## 5. Security features

- Passwords are stored as bcrypt hashes; every page's data goes through the server, which checks the user's role.
- All SQL uses parameters (no SQL injection).
- Login limits: 5 wrong tries per account and computer, 20 per computer, 30 per account in 10 minutes. Counted in the database.
- Forgot password with one-time links (valid 30 minutes) and change password.
- CSRF protection: origin check plus a secret token on every request that changes data.
- Security headers (Content-Security-Policy, X-Frame-Options, Permissions-Policy and more).
- Login stops working after 8 hours without activity.
- Doctors see only their own patients; every look at a patient's diagnosis history is written to the audit log.
- Money is stored in cents; payments and dispensing use database transactions.

## 6. Tests

`python -m unittest discover tests -v` runs the automatic tests (security, bookings, lab, pharmacy, PDF, audit, assistant and more). They do not need the database.

## 7. Project files

- `main.py`: starts the server, security rules, assistant chat
- `assistant_tools.py`, `simple_assistant.py`: what the assistant may do, and the free fallback answers
- `*_routes.py`: server code of each module (auth, patients, bookings, visits, lab, pharmacy, billing, staff, password, PDF, reports, audit, notifications)
- `db.py`, `ratelimit.py`, `mailer.py`: database connection, rate limits, emails
- `*.html` and `static/`: the pages, styles and scripts
- `database/`: SQL files (order above)
- `tests/`: automatic tests

## 8. How the assistant works

The assistant is Claude with *tools*. It never touches the database itself: it asks the server to run a tool, and the server runs it as the logged-in person.

- **Reads:** doctors, free appointment times, the person's own visits, lab results, prescriptions and invoices.
- **Saves:** the chat history and short notes it was asked to remember. Both are per account and can be deleted by the person.
- **Changes:** it can only *prepare* a booking, move or cancel. A Confirm button appears; the change is made only after the person presses it.
- **Safety:** it refuses questions about other people's data, passwords and system internals; emergency or self-harm phrases get a fixed reply that does not go through the AI; every record read through the assistant is written to the audit log.

## 9. Known limits

- The assistant chat sends the person's question to an external service (Anthropic). Do not type real patient data into it.
- Lists are loaded completely (no paging yet); fine for a clinic demo, not for thousands of patients.
- The drug-allergy check and the lab reference ranges are teaching examples, not a real drug or clinical database.
- **Never upload** `db_password.txt`, `.fa_secret_key` or `api_key.txt`.
