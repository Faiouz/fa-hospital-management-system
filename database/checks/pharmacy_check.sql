-- Run after testing the pharmacy. Nothing is changed.
USE fa_hospital;

-- Stock (it must go down by exactly the prescribed quantity after Dispense)
SELECT medication_id, name, strength, stock_qty, max_stock, reorder_level, expiry_date FROM medication ORDER BY name;

-- Prescriptions with their medicines
SELECT r.prescription_id, p.patient_code, r.status, r.issued_at, r.dispensed_at, m.name, i.dosage, i.duration_days, i.quantity
  FROM prescription r
  JOIN patient p ON p.patient_id = r.patient_id
  JOIN prescription_item i ON i.prescription_id = r.prescription_id
  JOIN medication m ON m.medication_id = i.medication_id
 ORDER BY r.prescription_id DESC, i.item_id;

-- Audit trail (no doses or notes are ever written here)
SELECT * FROM audit_log WHERE action LIKE 'RX_%' OR action LIKE 'STOCK_%' OR action LIKE 'MEDICINE_%' ORDER BY log_id DESC LIMIT 20;

-- The ready-made view for low stock and expiry
SELECT * FROM v_low_stock;
