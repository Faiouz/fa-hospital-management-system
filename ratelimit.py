"""Rate limits kept in the database (table rate_event, see 14_rate_event.sql).

Why the database and not a Python dictionary: the counters survive a restart of main.py and they
are the same for every worker process.

    count(kind, subject=None, ip=None, seconds=600)   how many events of this kind in the last seconds
    hit(kind, subject="", ip="")                      record one event
    clear(kind, subject="", ip="")                    forget the events of one subject from one address
    client_ip()                                       the address of the computer that sent this request
"""
import random

from flask import request

from db import execute, query


def client_ip():
    """Behind a proxy (nginx...) start the app with FA_PROXY_HOPS=1 so main.py can read the real address safely."""
    return (request.remote_addr or "?")[:45]


def count(kind, subject=None, ip=None, seconds=600):
    sql = "SELECT COUNT(*) AS n FROM rate_event WHERE kind = %s AND created_at > NOW() - INTERVAL %s SECOND"
    args = [kind, int(seconds)]
    if subject is not None:
        sql += " AND subject = %s"
        args.append(str(subject)[:120])
    if ip is not None:
        sql += " AND ip = %s"
        args.append(str(ip)[:45])
    return query(sql, args)[0]["n"]


def hit(kind, subject="", ip=""):
    execute("INSERT INTO rate_event (kind, subject, ip) VALUES (%s, %s, %s)", (kind, str(subject or "")[:120], str(ip or "")[:45]))
    if random.random() < 0.02:                  # now and then, throw away events older than one day
        execute("DELETE FROM rate_event WHERE created_at < NOW() - INTERVAL 1 DAY")


def clear(kind, subject="", ip=""):
    execute("DELETE FROM rate_event WHERE kind = %s AND subject = %s AND ip = %s", (kind, str(subject or "")[:120], str(ip or "")[:45]))
