-- Lab reference ranges with automatic flagging.
-- Run this ONCE as root in Workbench, BEFORE you start the new lab_routes.py. It keeps all your data.
-- (If you forget, the laboratory keeps working the old way: the technician ticks "Abnormal" by hand.)
--
-- How it works: for a test that has a row in lab_reference_range, the technician types the measured NUMBER.
-- The server picks the range that fits the patient (sex and age), compares, and sets the flag itself:
--   Low / Normal / High / Critical low / Critical high.   "Abnormal" in the rest of the app = any flag except Normal.
-- The range used is copied into the result (ref_low, ref_high, result_unit), so changing a range later
-- never rewrites an old result.
--
-- IMPORTANT: the numbers below are common ADULT textbook values, for teaching and demos. Reference ranges depend on the
-- laboratory, the machine and the method. Before real use, replace them with the ranges your own laboratory prints.
-- Children, and patients whose gender is "Other" or empty, match no range below: the technician then flags by hand.
USE fa_hospital;

CREATE TABLE IF NOT EXISTS lab_reference_range (
    range_id       INT UNSIGNED      NOT NULL AUTO_INCREMENT,
    lab_test_id    SMALLINT UNSIGNED NOT NULL,
    sex            ENUM('Any','Female','Male') NOT NULL DEFAULT 'Any',
    age_min_years  TINYINT UNSIGNED  NOT NULL DEFAULT 0,
    age_max_years  TINYINT UNSIGNED  NOT NULL DEFAULT 120,
    unit           VARCHAR(20)       NOT NULL,
    low_value      DECIMAL(10,2)     NULL,        -- below this: Low          (NULL = no lower limit)
    high_value     DECIMAL(10,2)     NULL,        -- above this: High         (NULL = no upper limit)
    critical_low   DECIMAL(10,2)     NULL,        -- below this: Critical low  (NULL = not used)
    critical_high  DECIMAL(10,2)     NULL,        -- above this: Critical high (NULL = not used)
    PRIMARY KEY (range_id),
    KEY ix_range_test (lab_test_id),
    CONSTRAINT fk_range_test FOREIGN KEY (lab_test_id) REFERENCES lab_test (lab_test_id) ON DELETE CASCADE
) ENGINE=InnoDB;

ALTER TABLE lab_request
    ADD COLUMN IF NOT EXISTS result_value DECIMAL(10,2) NULL,
    ADD COLUMN IF NOT EXISTS result_unit  VARCHAR(20)   NULL,
    ADD COLUMN IF NOT EXISTS ref_low      DECIMAL(10,2) NULL,
    ADD COLUMN IF NOT EXISTS ref_high     DECIMAL(10,2) NULL,
    ADD COLUMN IF NOT EXISTS result_flag  ENUM('Low','Normal','High','Critical low','Critical high') NULL;

-- the result text column was 255 characters but the page allows 2000 (and a ranged result adds one line of its own)
ALTER TABLE lab_request MODIFY result_text VARCHAR(2000) NULL;

-- more single-number tests, so the feature can be shown (a test with several parts, like "Full blood count", stays free text)
INSERT IGNORE INTO lab_test (name, price_cents) VALUES
 ('White cell count',1500),('Platelets',1500),('Creatinine',1800),('Potassium',1500),
 ('Sodium',1500),('Total cholesterol',2000),('HbA1c',3000);

INSERT INTO lab_reference_range (lab_test_id, sex, age_min_years, age_max_years, unit, low_value, high_value, critical_low, critical_high)
SELECT t.lab_test_id, v.sx, 18, 120, v.un, v.lo, v.hi, v.cl, v.ch
FROM (
  SELECT 'Haemoglobin' tn,'Female' sx,'g/dL' un,12.00 lo,15.50 hi,7.00 cl,20.00 ch UNION ALL
  SELECT 'Haemoglobin','Male','g/dL',13.50,17.50,7.00,20.00 UNION ALL
  SELECT 'Glucose','Any','mg/dL',70.00,99.00,40.00,400.00 UNION ALL            -- fasting
  SELECT 'White cell count','Any','x10^9/L',4.00,11.00,2.00,30.00 UNION ALL
  SELECT 'Platelets','Any','x10^9/L',150.00,450.00,20.00,1000.00 UNION ALL
  SELECT 'Creatinine','Female','mg/dL',0.60,1.10,NULL,NULL UNION ALL
  SELECT 'Creatinine','Male','mg/dL',0.70,1.30,NULL,NULL UNION ALL
  SELECT 'Potassium','Any','mmol/L',3.50,5.10,2.50,6.50 UNION ALL
  SELECT 'Sodium','Any','mmol/L',135.00,145.00,120.00,160.00 UNION ALL
  SELECT 'Total cholesterol','Any','mg/dL',NULL,200.00,NULL,NULL UNION ALL     -- "desirable" is below 200
  SELECT 'HbA1c','Any','%',4.00,5.60,NULL,NULL
) v
JOIN lab_test t ON t.name = v.tn
WHERE NOT EXISTS (SELECT 1 FROM lab_reference_range);                           -- only the first time

-- Check
SELECT t.name, r.sex, r.age_min_years, r.age_max_years, r.unit, r.low_value, r.high_value, r.critical_low, r.critical_high
FROM lab_reference_range r JOIN lab_test t ON t.lab_test_id = r.lab_test_id ORDER BY t.name, r.sex;

-- To change a range later, for example the upper glucose limit:
--   UPDATE lab_reference_range SET high_value = 100 WHERE lab_test_id = (SELECT lab_test_id FROM lab_test WHERE name = 'Glucose');
