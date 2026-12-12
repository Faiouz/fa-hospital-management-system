-- Run after testing staff management. Nothing is changed.
USE fa_hospital;

-- Staff with their login state (is_active must be the same on both sides)
SELECT s.staff_code, s.job_title, u.first_name, u.last_name, u.email, s.is_active AS staff_active, u.is_active AS login_active
  FROM staff s JOIN user_account u ON u.user_id = s.user_id ORDER BY s.staff_code;

-- Every doctor must have a row in doctor, every pharmacist in pharmacist ... : this must return NO rows
SELECT s.staff_code, s.job_title FROM staff s
 WHERE (s.job_title = 'Doctor'         AND s.staff_id NOT IN (SELECT staff_id FROM doctor))
    OR (s.job_title = 'Pharmacist'     AND s.staff_id NOT IN (SELECT staff_id FROM pharmacist))
    OR (s.job_title = 'Lab technician' AND s.staff_id NOT IN (SELECT staff_id FROM lab_technician));

-- Working hours and leave
SELECT s.staff_code, ds.weekday, ds.start_time, ds.end_time FROM doctor_schedule ds JOIN staff s ON s.staff_id = ds.doctor_id ORDER BY s.staff_code, ds.weekday, ds.start_time;
SELECT s.staff_code, l.start_date, l.end_date, l.reason FROM doctor_leave l JOIN staff s ON s.staff_id = l.doctor_id ORDER BY l.start_date;

-- Audit trail (passwords are never written)
SELECT * FROM audit_log WHERE action LIKE 'STAFF_%' OR action LIKE 'LEAVE_%' ORDER BY log_id DESC LIMIT 20;
