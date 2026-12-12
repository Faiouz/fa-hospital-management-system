"""Database connection for the FA Hospital prototype.

Put this file next to main.py. The password is never written in the code: it is read from the
environment variable FA_DB_PASSWORD or from the file db_password.txt. The other settings can be
changed with environment variables, otherwise the local defaults below are used.
"""
import os
import queue
import sys
from pathlib import Path

import pymysql
import pymysql.cursors

BASE = Path(__file__).resolve().parent


def _db_password():
    """The database password is NEVER written in the code.
    Put it in the environment variable FA_DB_PASSWORD, or in a file called db_password.txt
    next to this file (one line, no quotes). Do not upload or share that file."""
    pw = os.environ.get("FA_DB_PASSWORD", "").strip()
    if not pw:
        f = BASE / "db_password.txt"
        if f.is_file():
            # utf-8-sig ignores the invisible mark that Windows Notepad can put at the start of a file
            lines = f.read_text(encoding="utf-8-sig").strip().splitlines()
            pw = lines[0].strip() if lines else ""
    if not pw:
        sys.exit("Database password missing. Create the file db_password.txt (next to db.py) with the "
                 "password of the MariaDB user fa_app, or set FA_DB_PASSWORD.")
    return pw


CONFIG = {
    "host": os.environ.get("FA_DB_HOST", "127.0.0.1"),
    "port": int(os.environ.get("FA_DB_PORT", "3306")),
    "user": os.environ.get("FA_DB_USER", "fa_app"),
    "password": _db_password(),
    "database": os.environ.get("FA_DB_NAME", "fa_hospital"),
    "charset": "utf8mb4",
    "cursorclass": pymysql.cursors.DictCursor,   # rows come back as dictionaries
}


# --- connection reuse ------------------------------------------------------------------------
# Opening a new connection for every single query is slow, and on Windows every closed connection keeps its network
# port blocked for a few minutes ("WinError 10048: Only one usage of each socket address"). With several pages asking
# the server for news all day, the computer can run out of ports and the server then answers 500.
# So finished connections are kept in a small waiting line (the "pool") and reused. The rest of the project does not
# change: it still calls get_connection() and conn.close(). Here, close() gives the connection back to the pool.
POOL_SIZE = int(os.environ.get("FA_DB_POOL", "10"))        # how many idle connections are kept at most
_idle = queue.LifoQueue()


class _Borrowed:
    """A connection on loan from the pool. Everything works like a normal pymysql connection;
    only close() is different: it undoes unfinished work (rollback) and returns the connection to the pool."""

    def __init__(self, conn):
        self._conn = conn
        self._returned = False

    def __getattr__(self, name):                 # cursor(), commit(), rollback() ... go to the real connection
        return getattr(self._conn, name)

    def close(self):
        if self._returned:
            return
        self._returned = True
        try:
            self._conn.rollback()                # nothing half-done may reach the next user of this connection
            if _idle.qsize() < POOL_SIZE:
                _idle.put(self._conn)
                return
        except Exception:
            pass
        try:
            self._conn.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def get_connection():
    """A connection from the pool, or a new one when the pool is empty. Give it back with conn.close()."""
    while True:
        try:
            conn = _idle.get_nowait()
        except queue.Empty:
            return _Borrowed(pymysql.connect(**CONFIG))
        try:
            conn.ping(reconnect=False)           # is it still alive? (the database may have been restarted)
            return _Borrowed(conn)
        except Exception:
            try:
                conn.close()
            except Exception:
                pass


def query(sql, params=None):
    """Run a SELECT and return a list of rows (dictionaries)."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            return cur.fetchall()
    finally:
        conn.close()


def execute(sql, params=None):
    """Run an INSERT, UPDATE or DELETE. Returns the id of the new row (if any)."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            new_id = cur.lastrowid
        conn.commit()
        return new_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
