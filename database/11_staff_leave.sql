-- Run once in MySQL Workbench. Creates the table for doctor leave. Your data is not touched.
USE fa_hospital;

CREATE TABLE IF NOT EXISTS doctor_leave (
    leave_id    INT UNSIGNED NOT NULL AUTO_INCREMENT,
    doctor_id   INT UNSIGNED NOT NULL,
    start_date  DATE NOT NULL,
    end_date    DATE NOT NULL,
    reason      VARCHAR(120) NULL,
    created_by  INT UNSIGNED NULL,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (leave_id),
    KEY ix_leave_doctor (doctor_id, start_date, end_date),
    CONSTRAINT fk_leave_doctor  FOREIGN KEY (doctor_id)  REFERENCES doctor (staff_id) ON DELETE CASCADE,
    CONSTRAINT fk_leave_creator FOREIGN KEY (created_by) REFERENCES user_account (user_id) ON DELETE SET NULL,
    CONSTRAINT ck_leave_dates   CHECK (end_date >= start_date)
) ENGINE=InnoDB;

-- The demo department list used the name "Finance" in the pages and "Billing" in the database.
-- The pages now read the departments from the database, so nothing else to change.

-- The app user must be allowed to use the new table (04_app_user.sql gave rights only on the tables that existed).
GRANT SELECT, INSERT, UPDATE, DELETE ON fa_hospital.doctor_leave TO 'fa_app'@'localhost';
FLUSH PRIVILEGES;

-- Check
SHOW CREATE TABLE doctor_leave;
