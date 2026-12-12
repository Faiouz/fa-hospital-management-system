-- Creates the account that the Python app uses (not root).
-- It can read and change data in fa_hospital, but cannot drop tables or touch other databases.
--
-- BEFORE you run this file: replace CHANGE_ME_STRONG_PASSWORD with your own long password,
-- then put the SAME password in db_password.txt (next to db.py). Never share that password.
CREATE USER IF NOT EXISTS 'fa_app'@'localhost' IDENTIFIED BY 'CHANGE_ME_STRONG_PASSWORD';
GRANT SELECT, INSERT, UPDATE, DELETE ON fa_hospital.* TO 'fa_app'@'localhost';
FLUSH PRIVILEGES;

-- If fa_app already exists (your case), change its password with this line instead:
-- ALTER USER 'fa_app'@'localhost' IDENTIFIED BY 'YOUR_NEW_PASSWORD';
