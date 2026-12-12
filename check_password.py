"""Run this file once in PyCharm (right-click > Run 'check_password').
It tells you what is wrong with the password setup WITHOUT printing the password."""
import os
from pathlib import Path

BASE = Path(__file__).resolve().parent
print("Folder checked:", BASE)

if os.environ.get("FA_DB_PASSWORD", "").strip():
    print("PROBLEM? The environment variable FA_DB_PASSWORD is set. It is used INSTEAD of the file.")
    print("         Its length is", len(os.environ["FA_DB_PASSWORD"].strip()), "characters.")
else:
    print("OK: no FA_DB_PASSWORD environment variable.")

f = BASE / "db_password.txt"
if not f.is_file():
    print("PROBLEM: db_password.txt was not found in this folder.")
    others = [p.name for p in BASE.glob("db_password*")]
    print("         Files starting with db_password here:", others or "none")
else:
    raw = f.read_bytes()
    print("OK: db_password.txt found,", len(raw), "bytes.")
    if raw.startswith(b"\xef\xbb\xbf"):
        print("NOTE: the file starts with an invisible BOM mark (the new db.py ignores it).")
    text = raw.decode("utf-8-sig")
    lines = text.strip().splitlines()
    print("Lines in the file:", len(lines), "(should be 1)")
    pw = lines[0].strip() if lines else ""
    print("Password length:", len(pw), "characters")
    if pw[:1] in "'\"" or pw[-1:] in "'\"":
        print("PROBLEM: the password starts or ends with a quote mark. Remove the quotes from the file.")
    print("First character:", pw[:1], "| Last character:", pw[-1:] if pw else "")
