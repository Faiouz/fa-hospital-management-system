"""Checks for the connection pool in db.py. No database is needed: pymysql.connect is replaced by a fake connection."""
import os
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("FA_DB_PASSWORD", "only-for-tests")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import db                                                    # noqa: E402


class FakeConn:
    made = 0

    def __init__(self):
        FakeConn.made += 1
        self.alive, self.closed, self.rollbacks = True, False, 0

    def ping(self, reconnect=True):
        if not self.alive:
            raise RuntimeError("gone away")

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.closed = True

    def cursor(self):
        return "a cursor"


class Pool(unittest.TestCase):
    def setUp(self):
        FakeConn.made = 0
        while not db._idle.empty():
            db._idle.get_nowait()
        p = mock.patch.object(db.pymysql, "connect", lambda **kw: FakeConn())
        p.start()
        self.addCleanup(p.stop)

    def test_a_closed_connection_is_reused(self):
        a = db.get_connection(); first = a._conn; a.close()
        b = db.get_connection()
        self.assertIs(b._conn, first)
        self.assertEqual(FakeConn.made, 1)               # one real connection for two uses

    def test_close_rolls_back_unfinished_work(self):
        a = db.get_connection(); real = a._conn; a.close()
        self.assertEqual(real.rollbacks, 1)
        self.assertFalse(real.closed)                    # kept, not closed

    def test_closing_twice_returns_it_only_once(self):
        a = db.get_connection(); a.close(); a.close()
        self.assertEqual(db._idle.qsize(), 1)

    def test_a_borrowed_connection_behaves_like_a_connection(self):
        a = db.get_connection()
        self.assertEqual(a.cursor(), "a cursor")         # calls go through to the real connection
        with a:                                          # 'with conn' also gives it back
            pass
        self.assertEqual(db._idle.qsize(), 1)

    def test_a_dead_connection_is_dropped_and_replaced(self):
        a = db.get_connection(); dead = a._conn; a.close()
        dead.alive = False                               # the database was restarted
        b = db.get_connection()
        self.assertIsNot(b._conn, dead)
        self.assertTrue(dead.closed)
        self.assertEqual(FakeConn.made, 2)

    def test_the_pool_keeps_at_most_pool_size_idle_connections(self):
        many = [db.get_connection() for _ in range(db.POOL_SIZE + 4)]
        raw = [m._conn for m in many]
        for m in many:
            m.close()
        self.assertEqual(db._idle.qsize(), db.POOL_SIZE)
        self.assertEqual(sum(1 for r in raw if r.closed), 4)      # the extra ones are really closed

    def test_two_threads_never_share_a_connection(self):
        held, barrier = [], threading.Barrier(2)

        def work():
            c = db.get_connection()
            held.append(c._conn)
            barrier.wait()                               # both hold a connection at the same moment
            c.close()
        ts = [threading.Thread(target=work) for _ in range(2)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertIsNot(held[0], held[1])


class LoginPageMessage(unittest.TestCase):
    def test_a_server_error_is_not_reported_as_a_wrong_password(self):
        html = (Path(__file__).resolve().parent.parent / "login.html").read_text(encoding="utf-8")
        self.assertIn("res.status >= 500", html)
        self.assertLess(html.index("res.status >= 500"), html.rindex("password is not correct"))    # the 5xx case comes before the script's fallback message


if __name__ == "__main__":
    unittest.main()
