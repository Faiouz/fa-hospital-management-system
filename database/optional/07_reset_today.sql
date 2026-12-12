-- 07_reset_today.sql
-- OPTIONAL. Run it in MySQL Workbench whenever you want today's clinic back to the start:
-- every visit of today becomes "Booked" again, queue numbers and today's consultation notes are removed.
-- It only touches TODAY's visits. Bookings for other days and all other tables are not changed.
USE fa_hospital;
SET SQL_SAFE_UPDATES = 0;

DELETE c FROM consultation c
  JOIN appointment a ON a.appointment_id = c.appointment_id
 WHERE a.appointment_date = CURDATE();

DELETE FROM audit_log
 WHERE action = 'VISIT_DELAY_NOTICE'
   AND record_id IN (SELECT appointment_code FROM appointment WHERE appointment_date = CURDATE());

UPDATE appointment
   SET status = 'Booked', queue_ticket = NULL
 WHERE appointment_date = CURDATE()
   AND status IN ('Waiting', 'In consultation', 'Completed', 'No show');

SET SQL_SAFE_UPDATES = 1;

-- Check: every visit of today and its status
SELECT appointment_code, appointment_time, status, queue_ticket FROM appointment
 WHERE appointment_date = CURDATE() ORDER BY doctor_id, appointment_time;
