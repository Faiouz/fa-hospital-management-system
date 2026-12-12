-- Run once in MySQL Workbench. Keeps your data. Fixes two things in the demo data:
--   1. the seeded "Result ready" lab test had no result time and no result text, so the laboratory page hid it;
--   2. the medicines had no price (needed later for billing).
USE fa_hospital;
SET SQL_SAFE_UPDATES = 0;

UPDATE lab_request
   SET resulted_at = requested_at + INTERVAL 1 HOUR,
       result_text = 'Haemoglobin 9.8 g/dL, below the normal range'
 WHERE status = 'Result ready' AND resulted_at IS NULL;

UPDATE medication
   SET unit_price_cents = CASE name
         WHEN 'Amoxicillin' THEN 120
         WHEN 'Paracetamol' THEN 40
         WHEN 'Ibuprofen'   THEN 60
         WHEN 'Metformin'   THEN 90
         WHEN 'Salbutamol'  THEN 650
         ELSE unit_price_cents END
 WHERE unit_price_cents = 0;

SET SQL_SAFE_UPDATES = 1;

-- Check
SELECT lab_request_id, status, is_abnormal, result_text, resulted_at FROM lab_request;
SELECT name, strength, stock_qty, unit_price_cents FROM medication;
