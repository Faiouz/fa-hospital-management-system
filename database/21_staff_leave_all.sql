-- Run once in MySQL Workbench (as root). Leave for every kind of staff, not only doctors.
-- Doctor leave stays in doctor_leave (the booking pages and the assistant read it), so nothing that exists is changed.
-- Receptionists, laboratory technicians, pharmacists, billing staff and administrators get staff_leave.
-- Safe to run twice.
USE fa_hospital;

CREATE TABLE IF NOT EXISTS staff_leave (
    leave_id    INT UNSIGNED NOT NULL AUTO_INCREMENT,
    staff_id    INT UNSIGNED NOT NULL,
    start_date  DATE NOT NULL,
    end_date    DATE NOT NULL,
    reason      VARCHAR(120) NULL,
    created_by  INT UNSIGNED NULL,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (leave_id),
    KEY ix_staff_leave (staff_id, start_date, end_date),
    CONSTRAINT fk_staff_leave_staff   FOREIGN KEY (staff_id)   REFERENCES staff (staff_id) ON DELETE CASCADE,
    CONSTRAINT fk_staff_leave_creator FOREIGN KEY (created_by) REFERENCES user_account (user_id) ON DELETE SET NULL,
    CONSTRAINT ck_staff_leave_dates   CHECK (end_date >= start_date)
) ENGINE=InnoDB;

-- The app user may use the new table (04_app_user.sql already grants fa_hospital.*; this line is for a stricter set-up).
GRANT SELECT, INSERT, UPDATE, DELETE ON fa_hospital.staff_leave TO 'fa_app'@'localhost';
FLUSH PRIVILEGES;

-- Check
SHOW CREATE TABLE staff_leave;
