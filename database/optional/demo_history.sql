-- OPTIONAL, only for a demo of the Admin charts (reports.html).
-- It adds MADE-UP finished visits, invoices and payments for the last 13 days, so the charts are not empty.
-- All its rows are marked: appointment codes start with DM- and invoice numbers start with DM-INV-.
-- You can run this file again at any time: it first removes its own earlier rows (and only those), then adds new ones
-- for the 13 days before today, so the charts stay current.
-- To remove the demo rows for good, run only the three DELETE lines.
-- Run it in Workbench, connected as root. Do not use it on a real hospital database.
USE fa_hospital;
SET SQL_SAFE_UPDATES = 0;

-- 1. remove the demo rows from an earlier run (payments first, then invoices, then appointments)
DELETE FROM payment WHERE invoice_id IN (SELECT invoice_id FROM invoice WHERE invoice_no LIKE 'DM-INV-%');
DELETE FROM invoice WHERE invoice_no LIKE 'DM-INV-%';
DELETE FROM appointment WHERE appointment_code LIKE 'DM-%';

-- 2. helper lists (they disappear when this session ends)
DROP TEMPORARY TABLE IF EXISTS demo_n;
DROP TEMPORARY TABLE IF EXISTS demo_doc;
DROP TEMPORARY TABLE IF EXISTS demo_pat;
CREATE TEMPORARY TABLE demo_n (i INT PRIMARY KEY);
INSERT INTO demo_n (i) WITH RECURSIVE n AS (SELECT 1 AS i UNION ALL SELECT i + 1 FROM n WHERE i < 70) SELECT i FROM n;
CREATE TEMPORARY TABLE demo_doc AS SELECT staff_id, ROW_NUMBER() OVER (ORDER BY staff_id) - 1 AS k FROM doctor;
CREATE TEMPORARY TABLE demo_pat AS SELECT patient_id, ROW_NUMBER() OVER (ORDER BY patient_id) - 1 AS k FROM patient;
SET @docs = (SELECT COUNT(*) FROM demo_doc);
SET @pats = (SELECT COUNT(*) FROM demo_pat);

-- 3. finished visits: 70 visits in the 13 days before today; some doctors are busier than others;
--    about one visit in nine is cancelled and one in eleven is a no-show
INSERT INTO appointment (appointment_code, patient_id, doctor_id, appointment_date, appointment_time, reason, status)
SELECT CONCAT('DM-', n.i), p.patient_id, d.staff_id,
       CURDATE() - INTERVAL (1 + n.i MOD 13) DAY,
       MAKETIME(8 + n.i DIV 13, (n.i MOD 2) * 30, 0),
       'Demo visit (made-up data)',
       CASE WHEN n.i MOD 9 = 0 THEN 'Cancelled' WHEN n.i MOD 11 = 0 THEN 'No show' ELSE 'Completed' END
FROM demo_n n
JOIN demo_doc d ON d.k = (n.i * n.i) MOD @docs
JOIN demo_pat p ON p.k = (n.i * 7) MOD @pats;

-- 4. one paid invoice for every finished demo visit: consultation, sometimes laboratory tests, sometimes medicine
INSERT INTO invoice (invoice_no, patient_id, appointment_id, status, issued_at)
SELECT CONCAT('DM-INV-', SUBSTRING(a.appointment_code, 4)), a.patient_id, a.appointment_id, 'Paid',
       TIMESTAMP(a.appointment_date, a.appointment_time)
FROM appointment a WHERE a.appointment_code LIKE 'DM-%' AND a.status = 'Completed';

INSERT INTO invoice_item (invoice_id, description, quantity, unit_price_cents)
SELECT i.invoice_id, 'Consultation', 1, 4000 FROM invoice i WHERE i.invoice_no LIKE 'DM-INV-%';
INSERT INTO invoice_item (invoice_id, description, quantity, unit_price_cents)
SELECT i.invoice_id, 'Laboratory tests', 1, 2500 FROM invoice i
WHERE i.invoice_no LIKE 'DM-INV-%' AND SUBSTRING(i.invoice_no, 8) MOD 3 = 0;
INSERT INTO invoice_item (invoice_id, description, quantity, unit_price_cents)
SELECT i.invoice_id, 'Medication', 1, 1250 FROM invoice i
WHERE i.invoice_no LIKE 'DM-INV-%' AND SUBSTRING(i.invoice_no, 8) MOD 4 = 0;

-- 5. the payment: the full amount, one hour after the visit
INSERT INTO payment (invoice_id, amount_cents, method, paid_at)
SELECT b.invoice_id, b.total_cents,
       ELT(1 + SUBSTRING(b.invoice_no, 8) MOD 4, 'Cash', 'Card', 'Bank transfer', 'Insurance'),
       i.issued_at + INTERVAL 1 HOUR
FROM v_invoice_balance b JOIN invoice i ON i.invoice_id = b.invoice_id
WHERE b.invoice_no LIKE 'DM-INV-%' AND b.total_cents > 0;

-- 6. check: you should see about 13 days with visits, and the same number of paid invoices as finished visits
SELECT appointment_date, COUNT(*) AS finished_visits FROM appointment
WHERE appointment_code LIKE 'DM-%' AND status = 'Completed' GROUP BY appointment_date ORDER BY appointment_date;
SELECT COUNT(*) AS demo_invoices, SUM(total_cents) AS total_cents, SUM(paid_cents) AS paid_cents
FROM v_invoice_balance WHERE invoice_no LIKE 'DM-INV-%';
