-- 13_leave_check.sql   Read-only checks for TODO 0 (c) and the leave rule. Changes no data.
USE fa_hospital;

-- 1. What may the app user do? You should see SELECT, INSERT, UPDATE, DELETE on doctor_leave.
SHOW GRANTS FOR 'fa_app'@'localhost';

-- 2. If doctor_leave is missing from the list above, run these two lines (then run check 1 again).
-- GRANT SELECT, INSERT, UPDATE, DELETE ON fa_hospital.doctor_leave TO 'fa_app'@'localhost';
-- FLUSH PRIVILEGES;

-- 3. The leave that exists now (the booking page must refuse these days for these doctors).
SELECT s.staff_code, l.start_date, l.end_date, l.reason
  FROM doctor_leave l JOIN staff s ON s.staff_id = l.doctor_id
 ORDER BY l.start_date;

-- 4. After you try a booking on a leave day, this must show NO row for that doctor and day.
SELECT a.appointment_code, a.appointment_date, a.appointment_time, a.status
  FROM appointment a JOIN doctor_leave l ON l.doctor_id = a.doctor_id
   AND a.appointment_date BETWEEN l.start_date AND l.end_date
 WHERE a.status NOT IN ('Cancelled', 'No show') AND a.created_at > l.created_at;
