-- Drug allergy warning: when a doctor prescribes a medicine that clashes with one of the patient's allergies,
-- the server refuses once and shows a warning. The doctor can continue by writing a reason (it goes to audit_log).
-- This table tells the app which allergy words belong to which medicine (for example Amoxicillin is a penicillin).
-- Run this ONCE as root in Workbench, BEFORE you start the new pharmacy_routes.py.
-- (If you forget, the warning still works for the simple case where the allergy is the medicine's own name.)
-- This is a teaching list of keywords, NOT a real drug database. Add your own rows for new medicines.
USE fa_hospital;

CREATE TABLE IF NOT EXISTS medication_allergen (
    medication_name VARCHAR(80) NOT NULL,                -- the name used in the medication table, any capital letters
    allergen        VARCHAR(40) NOT NULL,                -- a word a patient's allergy may contain, e.g. penicillin
    PRIMARY KEY (medication_name, allergen)
) ENGINE=InnoDB;

INSERT IGNORE INTO medication_allergen (medication_name, allergen) VALUES
 ('Amoxicillin', 'penicillin'),
 ('Amoxicillin', 'amoxicillin'),
 ('Amoxicillin', 'beta-lactam'),
 ('Ibuprofen',   'nsaid'),
 ('Ibuprofen',   'aspirin'),
 ('Ibuprofen',   'ibuprofen'),
 ('Paracetamol', 'paracetamol'),
 ('Paracetamol', 'acetaminophen'),
 ('Metformin',   'metformin'),
 ('Salbutamol',  'salbutamol'),
 ('Salbutamol',  'albuterol');
