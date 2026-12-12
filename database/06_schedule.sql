-- Working days and hours of the six doctors (days come from the prototype; times from its 30-minute slots:
-- 09:00-12:00 and 14:00-15:00). weekday: 1 = Monday ... 7 = Sunday. Safe to run more than once.
USE fa_hospital;

INSERT IGNORE INTO doctor_schedule (doctor_id, weekday, start_time, end_time)
SELECT s.staff_id, v.wd, t.st, t.en
FROM (
  SELECT 'DOC-001' AS code, 1 AS wd
  UNION ALL SELECT 'DOC-001' AS code, 2 AS wd
  UNION ALL SELECT 'DOC-001' AS code, 3 AS wd
  UNION ALL SELECT 'DOC-001' AS code, 4 AS wd
  UNION ALL SELECT 'DOC-001' AS code, 5 AS wd
  UNION ALL SELECT 'DOC-002' AS code, 1 AS wd
  UNION ALL SELECT 'DOC-002' AS code, 2 AS wd
  UNION ALL SELECT 'DOC-002' AS code, 3 AS wd
  UNION ALL SELECT 'DOC-002' AS code, 4 AS wd
  UNION ALL SELECT 'DOC-008' AS code, 1 AS wd
  UNION ALL SELECT 'DOC-008' AS code, 2 AS wd
  UNION ALL SELECT 'DOC-008' AS code, 3 AS wd
  UNION ALL SELECT 'DOC-008' AS code, 4 AS wd
  UNION ALL SELECT 'DOC-008' AS code, 5 AS wd
  UNION ALL SELECT 'DOC-008' AS code, 6 AS wd
  UNION ALL SELECT 'DOC-009' AS code, 2 AS wd
  UNION ALL SELECT 'DOC-009' AS code, 3 AS wd
  UNION ALL SELECT 'DOC-009' AS code, 4 AS wd
  UNION ALL SELECT 'DOC-009' AS code, 5 AS wd
  UNION ALL SELECT 'DOC-009' AS code, 6 AS wd
  UNION ALL SELECT 'DOC-010' AS code, 1 AS wd
  UNION ALL SELECT 'DOC-010' AS code, 3 AS wd
  UNION ALL SELECT 'DOC-010' AS code, 4 AS wd
  UNION ALL SELECT 'DOC-010' AS code, 5 AS wd
  UNION ALL SELECT 'DOC-011' AS code, 1 AS wd
  UNION ALL SELECT 'DOC-011' AS code, 2 AS wd
  UNION ALL SELECT 'DOC-011' AS code, 3 AS wd
  UNION ALL SELECT 'DOC-011' AS code, 4 AS wd
  UNION ALL SELECT 'DOC-011' AS code, 5 AS wd
) v
JOIN staff s ON s.staff_code = v.code
JOIN (SELECT '09:00:00' AS st, '12:00:00' AS en UNION ALL SELECT '14:00:00', '15:00:00') t;
