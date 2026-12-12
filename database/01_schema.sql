-- ==========================================================================
-- FA Hospital - database schema (MySQL 8 / MariaDB 10.5+)
-- Run this file first. It creates the database and every table.
-- Money is stored in cents (integers), like the prototype does.
-- ==========================================================================
DROP DATABASE IF EXISTS fa_hospital;
CREATE DATABASE fa_hospital CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE fa_hospital;

-- --------------------------------------------------------------------------
-- 1. ACCOUNTS AND ROLES
-- --------------------------------------------------------------------------
CREATE TABLE role (
    role_id   TINYINT UNSIGNED NOT NULL AUTO_INCREMENT,
    name      VARCHAR(30) NOT NULL,
    PRIMARY KEY (role_id),
    UNIQUE KEY uq_role_name (name)
) ENGINE=InnoDB;

CREATE TABLE user_account (
    user_id        INT UNSIGNED NOT NULL AUTO_INCREMENT,
    role_id        TINYINT UNSIGNED NOT NULL,
    first_name     VARCHAR(60)  NOT NULL,
    last_name      VARCHAR(60)  NOT NULL,
    email          VARCHAR(120) NULL,
    phone          VARCHAR(20)  NULL,
    password_hash  CHAR(60)     NOT NULL,              -- BCrypt hash, never the password itself
    is_active      BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_login_at  DATETIME     NULL,
    PRIMARY KEY (user_id),
    UNIQUE KEY uq_user_email (email),
    UNIQUE KEY uq_user_phone (phone),
    CONSTRAINT fk_user_role FOREIGN KEY (role_id) REFERENCES role (role_id),
    CONSTRAINT ck_user_login CHECK (email IS NOT NULL OR phone IS NOT NULL)   -- log in with email or phone
) ENGINE=InnoDB;

-- --------------------------------------------------------------------------
-- 2. STAFF (one table for everyone + one small table per kind of staff)
-- --------------------------------------------------------------------------
CREATE TABLE department (
    department_id  SMALLINT UNSIGNED NOT NULL AUTO_INCREMENT,
    name           VARCHAR(80) NOT NULL,
    PRIMARY KEY (department_id),
    UNIQUE KEY uq_department_name (name)
) ENGINE=InnoDB;

CREATE TABLE staff (
    staff_id       INT UNSIGNED NOT NULL AUTO_INCREMENT,
    staff_code     VARCHAR(10)  NOT NULL,              -- DOC-001, LAB-004 ...
    user_id        INT UNSIGNED NOT NULL,
    department_id  SMALLINT UNSIGNED NULL,
    job_title      VARCHAR(40)  NOT NULL,              -- Doctor, Pharmacist, Lab technician ...
    phone          VARCHAR(20)  NULL,
    licence_no     VARCHAR(30)  NULL,
    is_active      BOOLEAN      NOT NULL DEFAULT TRUE,
    PRIMARY KEY (staff_id),
    UNIQUE KEY uq_staff_code (staff_code),
    UNIQUE KEY uq_staff_user (user_id),
    CONSTRAINT fk_staff_user FOREIGN KEY (user_id)       REFERENCES user_account (user_id),
    CONSTRAINT fk_staff_dept FOREIGN KEY (department_id) REFERENCES department (department_id)
) ENGINE=InnoDB;

CREATE TABLE doctor (
    staff_id          INT UNSIGNED NOT NULL,
    specialty         VARCHAR(80)  NOT NULL,
    room              VARCHAR(20)  NULL,
    years_experience  TINYINT UNSIGNED NULL,
    PRIMARY KEY (staff_id),
    CONSTRAINT fk_doctor_staff FOREIGN KEY (staff_id) REFERENCES staff (staff_id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE pharmacist (
    staff_id  INT UNSIGNED NOT NULL,
    counter   VARCHAR(20) NULL,
    PRIMARY KEY (staff_id),
    CONSTRAINT fk_pharmacist_staff FOREIGN KEY (staff_id) REFERENCES staff (staff_id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE lab_technician (
    staff_id  INT UNSIGNED NOT NULL,
    section   VARCHAR(40) NULL,
    PRIMARY KEY (staff_id),
    CONSTRAINT fk_labtech_staff FOREIGN KEY (staff_id) REFERENCES staff (staff_id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE doctor_schedule (
    schedule_id  INT UNSIGNED NOT NULL AUTO_INCREMENT,
    doctor_id    INT UNSIGNED NOT NULL,
    weekday      TINYINT UNSIGNED NOT NULL,            -- 1 = Monday ... 7 = Sunday
    start_time   TIME NOT NULL,
    end_time     TIME NOT NULL,
    PRIMARY KEY (schedule_id),
    UNIQUE KEY uq_schedule (doctor_id, weekday, start_time),
    CONSTRAINT fk_schedule_doctor FOREIGN KEY (doctor_id) REFERENCES doctor (staff_id) ON DELETE CASCADE,
    CONSTRAINT ck_schedule_day  CHECK (weekday BETWEEN 1 AND 7),
    CONSTRAINT ck_schedule_time CHECK (end_time > start_time)
) ENGINE=InnoDB;

-- --------------------------------------------------------------------------
-- 3. PATIENTS
-- --------------------------------------------------------------------------
CREATE TABLE patient (
    patient_id          INT UNSIGNED NOT NULL AUTO_INCREMENT,
    patient_code        VARCHAR(15)  NOT NULL,         -- PT-2026-0001
    user_id             INT UNSIGNED NULL,             -- only if the patient has a portal account
    full_name           VARCHAR(120) NOT NULL,
    date_of_birth       DATE         NOT NULL,
    gender              ENUM('Female','Male','Other') NULL,
    blood_group         ENUM('A+','A-','B+','B-','AB+','AB-','O+','O-') NULL,
    phone               VARCHAR(20)  NOT NULL,
    email               VARCHAR(120) NULL,
    address             VARCHAR(200) NULL,
    guardian_name       VARCHAR(120) NULL,             -- for patients under 18
    no_known_allergies  BOOLEAN      NOT NULL DEFAULT FALSE,
    status              ENUM('New','Active','Follow-up','Inactive') NOT NULL DEFAULT 'New',
    created_at          DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (patient_id),
    UNIQUE KEY uq_patient_code (patient_code),
    UNIQUE KEY uq_patient_user (user_id),
    KEY ix_patient_name (full_name),
    KEY ix_patient_phone (phone),
    CONSTRAINT fk_patient_user FOREIGN KEY (user_id) REFERENCES user_account (user_id)
) ENGINE=InnoDB;

CREATE TABLE emergency_contact (
    contact_id    INT UNSIGNED NOT NULL AUTO_INCREMENT,
    patient_id    INT UNSIGNED NOT NULL,
    name          VARCHAR(120) NOT NULL,
    relationship  VARCHAR(40)  NOT NULL,
    phone         VARCHAR(20)  NULL,
    PRIMARY KEY (contact_id),
    KEY ix_contact_patient (patient_id),
    CONSTRAINT fk_contact_patient FOREIGN KEY (patient_id) REFERENCES patient (patient_id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE allergy (
    allergy_id  INT UNSIGNED NOT NULL AUTO_INCREMENT,
    patient_id  INT UNSIGNED NOT NULL,
    substance   VARCHAR(80) NOT NULL,                  -- penicillin, peanuts ...
    reaction    VARCHAR(120) NULL,
    PRIMARY KEY (allergy_id),
    UNIQUE KEY uq_allergy (patient_id, substance),
    CONSTRAINT fk_allergy_patient FOREIGN KEY (patient_id) REFERENCES patient (patient_id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- --------------------------------------------------------------------------
-- 4. APPOINTMENTS, WAITING ROOM AND CONSULTATIONS
-- --------------------------------------------------------------------------
CREATE TABLE appointment (
    appointment_id    INT UNSIGNED NOT NULL AUTO_INCREMENT,
    appointment_code  VARCHAR(12) NOT NULL,            -- AP-1001
    patient_id        INT UNSIGNED NOT NULL,
    doctor_id         INT UNSIGNED NOT NULL,
    appointment_date  DATE NOT NULL,
    appointment_time  TIME NOT NULL,
    reason            VARCHAR(200) NULL,
    status            ENUM('Booked','Waiting','In consultation','Completed','Cancelled','No show')
                      NOT NULL DEFAULT 'Booked',
    queue_ticket      SMALLINT UNSIGNED NULL,          -- waiting-room number (A-14 = 14), set at check-in
    booked_by         INT UNSIGNED NULL,               -- the account that made the booking
    created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    -- A doctor cannot have two live visits at the same date and time.
    -- Cancelled and no-show visits are NULL here, so their slot can be booked again.
    live_slot VARCHAR(40) GENERATED ALWAYS AS (
        CASE WHEN status IN ('Cancelled','No show') THEN NULL
             ELSE CONCAT(doctor_id, '|', appointment_date, '|', appointment_time) END
    ) STORED,
    PRIMARY KEY (appointment_id),
    UNIQUE KEY uq_appointment_code (appointment_code),
    UNIQUE KEY uq_appointment_slot (live_slot),
    KEY ix_appointment_day (doctor_id, appointment_date),
    KEY ix_appointment_patient (patient_id),
    CONSTRAINT fk_appt_patient FOREIGN KEY (patient_id) REFERENCES patient (patient_id),
    CONSTRAINT fk_appt_doctor  FOREIGN KEY (doctor_id)  REFERENCES doctor (staff_id),
    CONSTRAINT fk_appt_booker  FOREIGN KEY (booked_by)  REFERENCES user_account (user_id)
) ENGINE=InnoDB;

CREATE TABLE consultation (
    consultation_id  INT UNSIGNED NOT NULL AUTO_INCREMENT,
    record_code      VARCHAR(15) NOT NULL,             -- CN-2026-0187
    appointment_id   INT UNSIGNED NOT NULL,
    diagnosis        VARCHAR(255) NULL,
    notes            TEXT NULL,
    treatment        TEXT NULL,
    follow_up_date   DATE NULL,
    started_at       DATETIME NULL,
    ended_at         DATETIME NULL,
    is_complete      BOOLEAN NOT NULL DEFAULT FALSE,   -- FALSE = "incomplete" in the doctor's list
    PRIMARY KEY (consultation_id),
    UNIQUE KEY uq_consultation_code (record_code),
    UNIQUE KEY uq_consultation_appt (appointment_id),  -- one consultation per visit
    CONSTRAINT fk_consult_appt FOREIGN KEY (appointment_id) REFERENCES appointment (appointment_id)
) ENGINE=InnoDB;

-- --------------------------------------------------------------------------
-- 5. LABORATORY
-- --------------------------------------------------------------------------
CREATE TABLE lab_test (
    lab_test_id  SMALLINT UNSIGNED NOT NULL AUTO_INCREMENT,
    name         VARCHAR(80) NOT NULL,
    price_cents  INT UNSIGNED NOT NULL DEFAULT 0,
    PRIMARY KEY (lab_test_id),
    UNIQUE KEY uq_lab_test_name (name)
) ENGINE=InnoDB;

CREATE TABLE lab_request (
    lab_request_id   INT UNSIGNED NOT NULL AUTO_INCREMENT,
    patient_id       INT UNSIGNED NOT NULL,
    consultation_id  INT UNSIGNED NULL,
    lab_test_id      SMALLINT UNSIGNED NOT NULL,
    requested_by     INT UNSIGNED NOT NULL,            -- the doctor
    technician_id    INT UNSIGNED NULL,                -- the lab technician who handles it
    status           ENUM('Requested','Sample collected','In analysis','Result ready') NOT NULL DEFAULT 'Requested',
    is_abnormal      BOOLEAN NULL,                     -- NULL until the result is ready
    result_text      VARCHAR(255) NULL,
    requested_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resulted_at      DATETIME NULL,
    PRIMARY KEY (lab_request_id),
    KEY ix_lab_status (status),
    KEY ix_lab_patient (patient_id),
    CONSTRAINT fk_lab_patient FOREIGN KEY (patient_id)      REFERENCES patient (patient_id),
    CONSTRAINT fk_lab_consult FOREIGN KEY (consultation_id) REFERENCES consultation (consultation_id),
    CONSTRAINT fk_lab_test    FOREIGN KEY (lab_test_id)     REFERENCES lab_test (lab_test_id),
    CONSTRAINT fk_lab_doctor  FOREIGN KEY (requested_by)    REFERENCES doctor (staff_id),
    CONSTRAINT fk_lab_tech    FOREIGN KEY (technician_id)   REFERENCES lab_technician (staff_id)
) ENGINE=InnoDB;

-- --------------------------------------------------------------------------
-- 6. PHARMACY
-- --------------------------------------------------------------------------
CREATE TABLE medication (
    medication_id     INT UNSIGNED NOT NULL AUTO_INCREMENT,
    name              VARCHAR(80) NOT NULL,
    strength          VARCHAR(30) NOT NULL,
    stock_qty         INT UNSIGNED NOT NULL DEFAULT 0,
    max_stock         INT UNSIGNED NOT NULL,
    reorder_level     INT UNSIGNED NOT NULL,
    expiry_date       DATE NULL,
    unit_price_cents  INT UNSIGNED NOT NULL DEFAULT 0,
    PRIMARY KEY (medication_id),
    UNIQUE KEY uq_medication (name, strength),
    CONSTRAINT ck_med_stock CHECK (stock_qty <= max_stock)
) ENGINE=InnoDB;

CREATE TABLE prescription (
    prescription_id  INT UNSIGNED NOT NULL AUTO_INCREMENT,
    consultation_id  INT UNSIGNED NOT NULL,
    patient_id       INT UNSIGNED NOT NULL,
    doctor_id        INT UNSIGNED NOT NULL,
    status           ENUM('Issued','Dispensed','Cancelled') NOT NULL DEFAULT 'Issued',
    issued_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    dispensed_by     INT UNSIGNED NULL,                -- the pharmacist
    dispensed_at     DATETIME NULL,
    PRIMARY KEY (prescription_id),
    KEY ix_rx_status (status),
    CONSTRAINT fk_rx_consult  FOREIGN KEY (consultation_id) REFERENCES consultation (consultation_id),
    CONSTRAINT fk_rx_patient  FOREIGN KEY (patient_id)      REFERENCES patient (patient_id),
    CONSTRAINT fk_rx_doctor   FOREIGN KEY (doctor_id)       REFERENCES doctor (staff_id),
    CONSTRAINT fk_rx_pharm    FOREIGN KEY (dispensed_by)    REFERENCES pharmacist (staff_id)
) ENGINE=InnoDB;

CREATE TABLE prescription_item (
    item_id          INT UNSIGNED NOT NULL AUTO_INCREMENT,
    prescription_id  INT UNSIGNED NOT NULL,
    medication_id    INT UNSIGNED NOT NULL,
    dosage           VARCHAR(80) NOT NULL,             -- "1 tablet, 3 times a day"
    duration_days    SMALLINT UNSIGNED NULL,
    quantity         SMALLINT UNSIGNED NOT NULL,
    PRIMARY KEY (item_id),
    UNIQUE KEY uq_rx_item (prescription_id, medication_id),
    CONSTRAINT fk_rxi_rx  FOREIGN KEY (prescription_id) REFERENCES prescription (prescription_id) ON DELETE CASCADE,
    CONSTRAINT fk_rxi_med FOREIGN KEY (medication_id)   REFERENCES medication (medication_id),
    CONSTRAINT ck_rxi_qty CHECK (quantity > 0)
) ENGINE=InnoDB;

CREATE TABLE doctor_leave (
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

-- --------------------------------------------------------------------------
-- 7. BILLING
-- --------------------------------------------------------------------------
CREATE TABLE invoice (
    invoice_id      INT UNSIGNED NOT NULL AUTO_INCREMENT,
    invoice_no      VARCHAR(15) NOT NULL,              -- INV-2026-0042
    patient_id      INT UNSIGNED NOT NULL,
    appointment_id  INT UNSIGNED NULL,
    status          ENUM('Unpaid','Part paid','Paid','Void') NOT NULL DEFAULT 'Unpaid',
    issued_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (invoice_id),
    UNIQUE KEY uq_invoice_no (invoice_no),
    KEY ix_invoice_patient (patient_id),
    CONSTRAINT fk_inv_patient FOREIGN KEY (patient_id)     REFERENCES patient (patient_id),
    CONSTRAINT fk_inv_appt    FOREIGN KEY (appointment_id) REFERENCES appointment (appointment_id)
) ENGINE=InnoDB;

CREATE TABLE invoice_item (
    item_id           INT UNSIGNED NOT NULL AUTO_INCREMENT,
    invoice_id        INT UNSIGNED NOT NULL,
    description       VARCHAR(160) NOT NULL,
    quantity          SMALLINT UNSIGNED NOT NULL DEFAULT 1,
    unit_price_cents  INT UNSIGNED NOT NULL,
    PRIMARY KEY (item_id),
    KEY ix_item_invoice (invoice_id),
    CONSTRAINT fk_item_invoice FOREIGN KEY (invoice_id) REFERENCES invoice (invoice_id) ON DELETE CASCADE,
    CONSTRAINT ck_item_qty CHECK (quantity > 0)
) ENGINE=InnoDB;

CREATE TABLE payment (
    payment_id    INT UNSIGNED NOT NULL AUTO_INCREMENT,
    invoice_id    INT UNSIGNED NOT NULL,
    amount_cents  INT UNSIGNED NOT NULL,
    method        ENUM('Cash','Card','Bank transfer','Insurance') NOT NULL,
    paid_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    received_by   INT UNSIGNED NULL,
    PRIMARY KEY (payment_id),
    KEY ix_payment_invoice (invoice_id),
    CONSTRAINT fk_pay_invoice  FOREIGN KEY (invoice_id)  REFERENCES invoice (invoice_id),
    CONSTRAINT fk_pay_receiver FOREIGN KEY (received_by) REFERENCES user_account (user_id),
    CONSTRAINT ck_pay_amount CHECK (amount_cents > 0)
) ENGINE=InnoDB;

-- --------------------------------------------------------------------------
-- 8. AUDIT TRAIL (who did what; useful for patient-data security)
-- --------------------------------------------------------------------------
CREATE TABLE audit_log (
    log_id      BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id     INT UNSIGNED NULL,
    action      VARCHAR(30)  NOT NULL,                 -- LOGIN, VIEW, CREATE, UPDATE, DELETE
    table_name  VARCHAR(40)  NULL,
    record_id   VARCHAR(30)  NULL,
    details     VARCHAR(255) NULL,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (log_id),
    KEY ix_audit_user (user_id, created_at),
    CONSTRAINT fk_audit_user FOREIGN KEY (user_id) REFERENCES user_account (user_id) ON DELETE SET NULL
) ENGINE=InnoDB;

-- --------------------------------------------------------------------------
-- 9. VIEWS (ready-made answers the pages will need)
-- --------------------------------------------------------------------------
CREATE VIEW v_invoice_balance AS
SELECT i.invoice_id, i.invoice_no, i.patient_id, i.status,
       COALESCE(it.total, 0)                         AS total_cents,
       COALESCE(pa.paid, 0)                          AS paid_cents,
       COALESCE(it.total, 0) - COALESCE(pa.paid, 0)  AS balance_cents
FROM invoice i
LEFT JOIN (SELECT invoice_id, SUM(quantity * unit_price_cents) AS total FROM invoice_item GROUP BY invoice_id) it ON it.invoice_id = i.invoice_id
LEFT JOIN (SELECT invoice_id, SUM(amount_cents) AS paid FROM payment GROUP BY invoice_id) pa ON pa.invoice_id = i.invoice_id;

CREATE VIEW v_low_stock AS
SELECT medication_id, name, strength, stock_qty, reorder_level, expiry_date,
       (stock_qty <= reorder_level)                  AS needs_reorder,
       (expiry_date IS NOT NULL AND expiry_date < CURRENT_DATE()) AS expired
FROM medication
WHERE stock_qty <= reorder_level OR (expiry_date IS NOT NULL AND expiry_date < CURRENT_DATE());

CREATE VIEW v_waiting_room AS
SELECT a.appointment_id, a.appointment_code, a.doctor_id, a.appointment_date, a.appointment_time,
       a.queue_ticket, a.status, p.patient_id, p.patient_code, p.full_name, a.reason
FROM appointment a
JOIN patient p ON p.patient_id = a.patient_id
WHERE a.status IN ('Waiting','In consultation')
ORDER BY a.doctor_id, a.queue_ticket;
