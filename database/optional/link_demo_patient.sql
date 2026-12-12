-- OPTIONAL, for a demo of the patient portal.
-- The demo patients (PT-2026-0001 ...) have no login. A person who signs up gets a NEW empty patient record.
-- This script gives a login you created (through the Sign up page) the records of demo patient PT-2026-0001
-- (Amara Osei: one finished visit and one bill), so "My health records" shows something.
--
-- 1. Sign up on the website as a Patient and write down the email you used.
-- 2. Replace YOUR_EMAIL_HERE below with that email, then run the whole file in Workbench.
USE fa_hospital;

SET @email = 'YOUR_EMAIL_HERE';
SET @u = (SELECT user_id FROM user_account WHERE email = @email AND role_id = (SELECT role_id FROM role WHERE name = 'Patient'));

UPDATE patient SET user_id = NULL WHERE user_id = @u;                       -- free the login from its empty record
UPDATE patient SET user_id = @u WHERE patient_code = 'PT-2026-0001' AND @u IS NOT NULL;

-- You should see ONE row with PT-2026-0001 and your user id. If the result is empty, the email was not found.
SELECT patient_code, full_name, user_id FROM patient WHERE user_id = @u;
