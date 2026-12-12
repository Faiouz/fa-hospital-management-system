-- Item 4: visit vitals and ICD-10 diagnosis code catalogue.
-- Safe to run repeatedly. Existing free-text consultation.diagnosis is preserved.
USE fa_hospital;

CREATE TABLE IF NOT EXISTS diagnosis_code (
    code VARCHAR(8) NOT NULL,
    title VARCHAR(255) NOT NULL,
    PRIMARY KEY (code),
    KEY ix_diagnosis_title (title)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS vital_sign (
    vital_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
    appointment_id INT UNSIGNED NOT NULL,
    systolic SMALLINT UNSIGNED NULL,
    diastolic SMALLINT UNSIGNED NULL,
    weight_kg DECIMAL(6,2) NULL,
    temperature_c DECIMAL(4,1) NULL,
    pulse SMALLINT UNSIGNED NULL,
    recorded_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (vital_id),
    UNIQUE KEY uq_vital_appointment (appointment_id),
    CONSTRAINT fk_vital_appointment FOREIGN KEY (appointment_id)
        REFERENCES appointment (appointment_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

ALTER TABLE consultation ADD COLUMN IF NOT EXISTS diagnosis_code VARCHAR(8)
    CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NULL;

-- MariaDB 10.4 does not support IF NOT EXISTS for every ALTER TABLE constraint type.
-- Use information_schema checks so this file can safely be run more than once.
DROP PROCEDURE IF EXISTS fa_item4_add_consultation_code_fk;
DELIMITER //
CREATE PROCEDURE fa_item4_add_consultation_code_fk()
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.statistics
                   WHERE table_schema = DATABASE() AND table_name = 'consultation'
                     AND index_name = 'ix_consultation_diagnosis_code') THEN
        ALTER TABLE consultation ADD INDEX ix_consultation_diagnosis_code (diagnosis_code);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM information_schema.table_constraints
                   WHERE constraint_schema = DATABASE() AND table_name = 'consultation'
                     AND constraint_name = 'fk_consultation_diagnosis_code') THEN
        ALTER TABLE consultation ADD CONSTRAINT fk_consultation_diagnosis_code
            FOREIGN KEY (diagnosis_code) REFERENCES diagnosis_code (code);
    END IF;
END//
DELIMITER ;
CALL fa_item4_add_consultation_code_fk();
DROP PROCEDURE fa_item4_add_consultation_code_fk;

INSERT INTO diagnosis_code (code, title) VALUES
('A00.9','Cholera, unspecified'),
('A09','Other gastroenteritis and colitis of infectious and unspecified origin'),
('A15.9','Respiratory tuberculosis, unspecified'),
('A16.9','Respiratory tuberculosis unspecified, without mention of bacteriological or histological confirmation'),
('A49.9','Bacterial infection, unspecified'),
('A60.9','Anogenital herpesviral infection, unspecified'),
('A90','Dengue fever [classical dengue]'),
('B00.9','Herpesviral infection, unspecified'),
('B18.1','Chronic viral hepatitis B without delta-agent'),
('B20','Human immunodeficiency virus [HIV] disease'),
('B34.9','Viral infection, unspecified'),
('B35.4','Tinea corporis'),
('B37.9','Candidiasis, unspecified'),
('D50.9','Iron deficiency anaemia, unspecified'),
('D64.9','Anaemia, unspecified'),
('E03.9','Hypothyroidism, unspecified'),
('E05.9','Thyrotoxicosis, unspecified'),
('E10.9','Type 1 diabetes mellitus without complications'),
('E11','Non-insulin-dependent diabetes mellitus'),
('E11.9','Type 2 diabetes mellitus without complications'),
('E14.9','Unspecified diabetes mellitus without complications'),
('E55.9','Vitamin D deficiency, unspecified'),
('E66.9','Obesity, unspecified'),
('E78.5','Hyperlipidaemia, unspecified'),
('F32.9','Depressive episode, unspecified'),
('F41.9','Anxiety disorder, unspecified'),
('G43.9','Migraine, unspecified'),
('G44.2','Tension-type headache'),
('G47.0','Disorders of initiating and maintaining sleep [insomnias]'),
('H10.9','Conjunctivitis, unspecified'),
('H66.9','Otitis media, unspecified'),
('I10','Essential (primary) hypertension'),
('I20.9','Angina pectoris, unspecified'),
('I25.1','Atherosclerotic heart disease'),
('I48.9','Atrial fibrillation and flutter, unspecified'),
('I50.9','Heart failure, unspecified'),
('J00','Acute nasopharyngitis [common cold]'),
('J02.9','Acute pharyngitis, unspecified'),
('J03.9','Acute tonsillitis, unspecified'),
('J04.0','Acute laryngitis'),
('J06.9','Acute upper respiratory infection, unspecified'),
('J18.9','Pneumonia, unspecified organism'),
('J20','Acute bronchitis'),
('J20.9','Acute bronchitis, unspecified'),
('J30.9','Allergic rhinitis, unspecified'),
('J40','Bronchitis, not specified as acute or chronic'),
('J45.9','Asthma, unspecified'),
('J44.9','Chronic obstructive pulmonary disease, unspecified'),
('K21.9','Gastro-oesophageal reflux disease without oesophagitis'),
('K25.9','Gastric ulcer, unspecified as acute or chronic, without haemorrhage or perforation'),
('K29','Gastritis and duodenitis'),
('K29.7','Gastritis, unspecified'),
('K30','Functional dyspepsia'),
('K35.8','Other and unspecified acute appendicitis'),
('K52.9','Noninfective gastroenteritis and colitis, unspecified'),
('K59.0','Constipation'),
('K80.2','Calculus of gallbladder without cholecystitis'),
('L20.9','Atopic dermatitis, unspecified'),
('L23.9','Allergic contact dermatitis, unspecified cause'),
('L30.9','Dermatitis, unspecified'),
('L50.9','Urticaria, unspecified'),
('M17.9','Osteoarthritis of knee, unspecified'),
('M25.5','Pain in joint'),
('M54.2','Cervicalgia'),
('M54.5','Low back pain'),
('M54.9','Dorsalgia, unspecified'),
('M79.1','Myalgia'),
('M79.3','Panniculitis, unspecified'),
('N30.0','Acute cystitis'),
('N39.0','Urinary tract infection, site not specified'),
('N40','Hyperplasia of prostate'),
('N76.0','Acute vaginitis'),
('N92.0','Excessive and frequent menstruation with regular cycle'),
('R05','Cough'),
('R06.0','Dyspnoea'),
('R07.4','Chest pain, unspecified'),
('R10.4','Other and unspecified abdominal pain'),
('R11','Nausea and vomiting'),
('R19.7','Diarrhoea, unspecified'),
('R30.0','Dysuria'),
('R50.9','Fever, unspecified'),
('R51','Headache'),
('R53','Malaise and fatigue'),
('S06.0','Concussion'),
('T14.9','Injury, unspecified'),
('U07.1','COVID-19, virus identified'),
('Z00.0','General medical examination'),
('Z23','Need for immunization against single bacterial diseases')
ON DUPLICATE KEY UPDATE title = VALUES(title);
