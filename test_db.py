"""Run this file in PyCharm (right-click > Run 'test_db') to check the connection."""
from db import query

print("Connected to MySQL version:", query("SELECT VERSION() AS v")[0]["v"])

for table in ("user_account", "patient", "appointment", "medication", "invoice"):
    n = query(f"SELECT COUNT(*) AS n FROM {table}")[0]["n"]
    print(f"  {table:<14} {n} rows")

print("\nWaiting room today:")
for r in query("SELECT queue_ticket, full_name, status FROM v_waiting_room WHERE appointment_date = CURRENT_DATE()"):
    print(f"  A-{r['queue_ticket']:<3} {r['full_name']:<18} {r['status']}")

print("\nAll good. The database is connected.")


