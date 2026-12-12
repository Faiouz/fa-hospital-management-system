-- Run these in MySQL Workbench after testing the laboratory. Nothing is changed.
USE fa_hospital;

-- 1. Requests with the doctor, the technician and the result.
SELECT r.lab_request_id, t.name AS test, p.patient_code, r.status, r.is_abnormal, r.result_text,
       r.technician_id, r.requested_at, r.resulted_at
  FROM lab_request r JOIN lab_test t ON t.lab_test_id = r.lab_test_id JOIN patient p ON p.patient_id = r.patient_id
 ORDER BY r.lab_request_id DESC;

-- 2. The audit trail (the result text is never written here).
SELECT * FROM audit_log WHERE action LIKE 'LAB_%' ORDER BY log_id DESC LIMIT 20;
