-- Run after testing billing. Nothing is changed.
USE fa_hospital;

-- Invoices with total, paid and balance (the totals come from the view, in cents)
SELECT b.invoice_no, p.patient_code, b.status, b.total_cents, b.paid_cents, b.balance_cents, i.appointment_id, i.issued_at
  FROM v_invoice_balance b JOIN invoice i ON i.invoice_id = b.invoice_id JOIN patient p ON p.patient_id = b.patient_id
 ORDER BY b.invoice_id DESC;

-- The lines and the payments of every invoice
SELECT i.invoice_no, t.description, t.quantity, t.unit_price_cents FROM invoice_item t JOIN invoice i ON i.invoice_id = t.invoice_id ORDER BY i.invoice_id DESC, t.item_id;
SELECT i.invoice_no, y.amount_cents, y.method, y.paid_at, y.received_by FROM payment y JOIN invoice i ON i.invoice_id = y.invoice_id ORDER BY y.payment_id DESC;

-- The status must agree with the money: this must return NO rows
SELECT invoice_no, status, total_cents, paid_cents FROM v_invoice_balance
 WHERE status <> 'Void' AND ((paid_cents = 0 AND status <> 'Unpaid') OR (paid_cents > 0 AND paid_cents < total_cents AND status <> 'Part paid')
    OR (paid_cents >= total_cents AND status <> 'Paid'));

-- Audit trail (the amount is there, never card details)
SELECT * FROM audit_log WHERE action IN ('INVOICE_CREATE', 'PAYMENT', 'INVOICE_VOID') ORDER BY log_id DESC LIMIT 20;
