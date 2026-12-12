-- ==========================================================================
-- FA Hospital - demo data copied from the prototype. Run after 01_schema.sql.
-- All demo accounts use the password Staff1234 (stored as a BCrypt hash).
-- ==========================================================================
USE fa_hospital;
SET @pw = '$2a$10$Ce3wbqIj4Kahg46EZMB06O8NxuXuhrHxVIFabAB4sp/ThHFllZat6';

INSERT INTO role (name) VALUES
 ('Admin'),('Doctor'),('Receptionist'),('Lab'),('Pharmacist'),('Billing'),('Patient'),('Visitor');

INSERT INTO department (name) VALUES
 ('Outpatient clinic'),('Cardiology'),('Paediatrics'),('Dermatology'),("Women's health"),
 ('Orthopaedics'),('Pharmacy'),('Laboratory'),('Front desk'),('Administration'),('Billing');

-- Staff accounts --------------------------------------------------------------
INSERT INTO user_account (role_id, first_name, last_name, email, password_hash)
SELECT r.role_id, v.f, v.l, v.e, @pw
FROM (
  SELECT 'Doctor' rn,'Amina' f,'Lin' l,'doctor@fahospital.example' e UNION ALL
  SELECT 'Doctor','Daniel','Okafor','okafor@fahospital.example' UNION ALL
  SELECT 'Doctor','Sofia','Martins','martins@fahospital.example' UNION ALL
  SELECT 'Doctor','Karim','Haddad','haddad@fahospital.example' UNION ALL
  SELECT 'Doctor','Priyanka','Menon','menon@fahospital.example' UNION ALL
  SELECT 'Doctor','James','Whitfield','whitfield@fahospital.example' UNION ALL
  SELECT 'Receptionist','Sara','Haddad','reception@fahospital.example' UNION ALL
  SELECT 'Lab','Priya','Nair','lab@fahospital.example' UNION ALL
  SELECT 'Pharmacist','Carlos','Rossi','pharmacy@fahospital.example' UNION ALL
  SELECT 'Billing','Noah','Adeyemi','billing@fahospital.example' UNION ALL
  SELECT 'Admin','Femi','Adeyemi','admin@fahospital.example'
) v JOIN role r ON r.name = v.rn;

INSERT INTO staff (staff_code, user_id, department_id, job_title, phone, licence_no)
SELECT v.code, u.user_id, d.department_id, v.title, NULLIF(v.ph,''), NULLIF(v.lic,'')
FROM (
  SELECT 'DOC-001' code,'doctor@fahospital.example' em,'Outpatient clinic' dep,'Doctor' title,'07700 900801' ph,'GMC1234567' lic UNION ALL
  SELECT 'DOC-002','okafor@fahospital.example','Cardiology','Doctor','07700 900802','GMC2345678' UNION ALL
  SELECT 'DOC-008','martins@fahospital.example','Paediatrics','Doctor','07700 900808','GMC3456789' UNION ALL
  SELECT 'DOC-009','haddad@fahospital.example','Dermatology','Doctor','','GMC4567890' UNION ALL
  SELECT 'DOC-010','menon@fahospital.example',"Women's health",'Doctor','07700 900810','GMC5678901' UNION ALL
  SELECT 'DOC-011','whitfield@fahospital.example','Orthopaedics','Doctor','07700 900811','' UNION ALL
  SELECT 'PHM-003','pharmacy@fahospital.example','Pharmacy','Pharmacist','07700 900803','PHM-45821' UNION ALL
  SELECT 'LAB-004','lab@fahospital.example','Laboratory','Lab technician','07700 900804','' UNION ALL
  SELECT 'REC-005','reception@fahospital.example','Front desk','Receptionist','07700 900805','' UNION ALL
  SELECT 'ADM-006','admin@fahospital.example','Administration','Administrator','','' UNION ALL
  SELECT 'BIL-007','billing@fahospital.example','Billing','Billing staff','',''
) v
JOIN user_account u ON u.email = v.em
JOIN department d   ON d.name  = v.dep;

INSERT INTO doctor (staff_id, specialty, room, years_experience)
SELECT s.staff_id, v.sp, v.rm, v.yr
FROM (
  SELECT 'DOC-001' c,'General medicine' sp,'Room 2' rm,18 yr UNION ALL
  SELECT 'DOC-002','Cardiology','Room 4',NULL UNION ALL
  SELECT 'DOC-008','Paediatrics','Room 1',9 UNION ALL
  SELECT 'DOC-009','Dermatology','Room 5',NULL UNION ALL
  SELECT 'DOC-010','Obstetrics and gynaecology','Room 3',20 UNION ALL
  SELECT 'DOC-011','Orthopaedics','Room 6',NULL
) v JOIN staff s ON s.staff_code = v.c;

INSERT INTO pharmacist (staff_id, counter)    SELECT staff_id, 'Counter 1'   FROM staff WHERE staff_code = 'PHM-003';
INSERT INTO lab_technician (staff_id, section) SELECT staff_id, 'Blood tests' FROM staff WHERE staff_code = 'LAB-004';

-- Patients --------------------------------------------------------------------
INSERT INTO patient (patient_code, full_name, date_of_birth, gender, blood_group, phone, email, address, status) VALUES
 ('PT-2026-0001','Amara Osei',    '1992-04-12','Female','O+', '07700 900123','amara.osei@example.com',    '14 Elm Road, Bristol BS1 4AB','Active'),
 ('PT-2026-0002','Raj Patel',     '1990-08-03','Male',  'B+', '07700 900456','raj.patel@example.com',     '8 Mill Lane, Leeds LS2 9JT','Follow-up'),
 ('PT-2026-0003','Maria Gonzalez','1985-02-19','Female','A+', '07700 900789','maria.gonzalez@example.com','52 Station Road, Bath BA1 1AA','Active'),
 ('PT-2026-0004',"Liam O'Connor", '1997-06-30','Male',  'A-', '07700 900234',NULL,NULL,'New'),
 ('PT-2026-0005','Fatima Hassan', '1963-01-25','Female','O+', '07700 900567','fatima.hassan@example.com', '3 Park View, Cardiff CF10 3AT','Active'),
 ('PT-2026-0006','Chen Wei',      '1978-11-02','Male',  'AB+','07700 900890','chen.wei@example.com',      '27 River Street, York YO1 7HZ','Inactive'),
 ('PT-2026-0007','Grace Mensah',  '1974-09-14','Female','B-', '07700 900321','grace.mensah@example.com',  '9 Oak Close, Exeter EX4 4QJ','Active'),
 ('PT-2026-0008','Sofia Almeida', '1999-05-21','Female','A+', '07700 900654','sofia.almeida@example.com', '71 Harbour Road, Plymouth PL1 2AB','New'),
 ('PT-2026-0009','Tom Becker',    '1981-03-08','Male',  NULL, '07700 900987','tom.becker@example.com',    '5 High Street, Oxford OX1 4AH','Active');

INSERT INTO emergency_contact (patient_id, name, relationship, phone)
SELECT p.patient_id, v.n, v.r, NULLIF(v.ph,'')
FROM (
  SELECT 'PT-2026-0001' c,'Kofi Osei' n,'Brother' r,'07700 900111' ph UNION ALL
  SELECT 'PT-2026-0002','Anita Patel','Spouse','07700 900222' UNION ALL
  SELECT 'PT-2026-0003','Luis Gonzalez','Husband','07700 900333' UNION ALL
  SELECT 'PT-2026-0004',"Siobhan O'Connor",'Mother','07700 900444' UNION ALL
  SELECT 'PT-2026-0005','Omar Hassan','Son','07700 900555' UNION ALL
  SELECT 'PT-2026-0006','Mei Wei','Wife','07700 900666' UNION ALL
  SELECT 'PT-2026-0007','Daniel Mensah','Son','07700 900777' UNION ALL
  SELECT 'PT-2026-0009','Helen Becker','Wife','07700 900999'
) v JOIN patient p ON p.patient_code = v.c;

INSERT INTO allergy (patient_id, substance)
SELECT patient_id, 'penicillin' FROM patient WHERE patient_code = 'PT-2026-0001';

-- Today's clinic for Dr. Amina Lin (dates are relative to the day you run this file) ----
INSERT INTO appointment (appointment_code, patient_id, doctor_id, appointment_date, appointment_time, reason, status, queue_ticket)
SELECT v.code, p.patient_id, s.staff_id, CURRENT_DATE() + INTERVAL v.dd DAY, v.t, v.why, v.st, v.tk
FROM (
  SELECT 'AP-1001' code,'PT-2026-0007' pc,'DOC-001' dc,0 dd,'08:00' t,'Blood pressure review' why,'Completed' st,13 tk UNION ALL
  SELECT 'AP-1002','PT-2026-0001','DOC-001',0,'08:30','Cough for five days','In consultation',14 UNION ALL
  SELECT 'AP-1003','PT-2026-0003','DOC-001',0,'09:00','Follow-up','Waiting',15 UNION ALL
  SELECT 'AP-1004','PT-2026-0004','DOC-001',0,'09:30','Back pain','Waiting',16 UNION ALL
  SELECT 'AP-1005','PT-2026-0005','DOC-001',0,'10:00','Skin rash','Waiting',17 UNION ALL
  SELECT 'AP-1006','PT-2026-0002','DOC-001',0,'10:30','Check-up','Waiting',18 UNION ALL
  SELECT 'AP-1007','PT-2026-0008','DOC-001',0,'11:15','New patient','Booked',NULL UNION ALL
  SELECT 'AP-1008','PT-2026-0009','DOC-001',0,'11:45','Follow-up','Booked',NULL UNION ALL
  SELECT 'AP-1009','PT-2026-0001','DOC-001',1,'09:30','Booked visit','Booked',NULL UNION ALL
  SELECT 'AP-1010','PT-2026-0002','DOC-002',1,'11:00','Booked visit','Booked',NULL UNION ALL
  SELECT 'AP-1011','PT-2026-0003','DOC-001',2,'14:00','Booked visit','Booked',NULL
) v
JOIN patient p ON p.patient_code = v.pc
JOIN staff   s ON s.staff_code   = v.dc;

INSERT INTO consultation (record_code, appointment_id, diagnosis, started_at, ended_at, is_complete)
SELECT 'CN-2026-0187', appointment_id, 'Mild hypertension', NOW() - INTERVAL 60 MINUTE, NOW() - INTERVAL 25 MINUTE, TRUE
FROM appointment WHERE appointment_code = 'AP-1001';
INSERT INTO consultation (record_code, appointment_id, started_at, is_complete)
SELECT 'CN-2026-0188', appointment_id, NOW() - INTERVAL 6 MINUTE, FALSE
FROM appointment WHERE appointment_code = 'AP-1002';

-- Laboratory ------------------------------------------------------------------
INSERT INTO lab_test (name, price_cents) VALUES
 ('Full blood count',2500),('Glucose',1500),('Urine culture',2000),('Haemoglobin',1800);

INSERT INTO lab_request (patient_id, lab_test_id, requested_by, technician_id, status, is_abnormal, result_text, requested_at, resulted_at)
SELECT p.patient_id, t.lab_test_id, d.staff_id, lt.staff_id, v.st, v.ab, v.rt, NOW() - INTERVAL 2 HOUR, IF(v.st = 'Result ready', NOW() - INTERVAL 1 HOUR, NULL)
FROM (
  SELECT 'PT-2026-0002' pc,'Full blood count' tn,'Requested' st,NULL ab,NULL rt UNION ALL
  SELECT 'PT-2026-0003','Glucose','Sample collected',NULL,NULL UNION ALL
  SELECT 'PT-2026-0004','Urine culture','In analysis',NULL,NULL UNION ALL
  SELECT 'PT-2026-0005','Haemoglobin','Result ready',1,'Haemoglobin 9.8 g/dL, below the normal range'
) v
JOIN patient p ON p.patient_code = v.pc
JOIN lab_test t ON t.name = v.tn
JOIN staff d  ON d.staff_code  = 'DOC-001'
JOIN staff lt ON lt.staff_code = 'LAB-004';

-- Pharmacy stock ----------------------------------------------------------------
INSERT INTO medication (name, strength, stock_qty, max_stock, reorder_level, expiry_date, unit_price_cents) VALUES
 ('Amoxicillin','500 mg',120,200, 50,'2027-08-31',120),
 ('Paracetamol','500 mg',340,400,100,'2028-01-31', 40),
 ('Ibuprofen',  '200 mg', 18,200, 50,'2027-05-31', 60),
 ('Metformin',  '850 mg', 64,150, 40,'2027-11-30', 90),
 ('Salbutamol', 'Inhaler',22, 60, 15,'2026-06-30',650);

-- One open invoice (amounts in cents: 40.00 + 25.00 + 12.50, 30.00 paid) -------------
INSERT INTO invoice (invoice_no, patient_id, status)
SELECT 'INV-2026-0042', patient_id, 'Part paid' FROM patient WHERE patient_code = 'PT-2026-0001';
INSERT INTO invoice_item (invoice_id, description, unit_price_cents)
SELECT invoice_id, v.d, v.a FROM invoice
JOIN (SELECT 'Consultation' d, 4000 a UNION ALL SELECT 'Laboratory tests',2500 UNION ALL SELECT 'Medication',1250) v
WHERE invoice_no = 'INV-2026-0042';
INSERT INTO payment (invoice_id, amount_cents, method, received_by)
SELECT i.invoice_id, 3000, 'Card', u.user_id FROM invoice i JOIN user_account u ON u.email = 'billing@fahospital.example'
WHERE i.invoice_no = 'INV-2026-0042';
