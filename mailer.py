"""Sends the emails of the app (password reset links).

Real emails need an SMTP account. Set these environment variables (PyCharm: Run > Edit Configurations):
    FA_SMTP_HOST      for example smtp.gmail.com
    FA_SMTP_PORT      587 (default) or 465
    FA_SMTP_USER      the login of the mail account
    FA_SMTP_PASSWORD  its password (for Gmail: an "app password")
    FA_SMTP_FROM      the sender address (default: FA_SMTP_USER)

Without FA_SMTP_HOST nothing is sent. The message is printed in the PyCharm Run window instead, so you can
test "Forgot password" on your own computer and copy the link from there.
"""
import os
import smtplib
import ssl
from email.message import EmailMessage


def send(to, subject, body):
    host = os.environ.get("FA_SMTP_HOST", "").strip()
    if not host:
        print("\n" + "=" * 70 + "\n[MAIL NOT SENT: FA_SMTP_HOST is not set. This is the message:]\nTo: %s\nSubject: %s\n\n%s\n" % (to, subject, body) + "=" * 70 + "\n")
        return False
    user = os.environ.get("FA_SMTP_USER", "").strip()
    msg = EmailMessage()
    msg["To"], msg["Subject"] = to, subject
    msg["From"] = os.environ.get("FA_SMTP_FROM", "").strip() or user
    msg.set_content(body)
    try:
        port = int(os.environ.get("FA_SMTP_PORT", "587"))
        ctx = ssl.create_default_context()
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=15, context=ctx) as s:
                if user: s.login(user, os.environ.get("FA_SMTP_PASSWORD", ""))
                s.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=15) as s:
                s.starttls(context=ctx)
                if user: s.login(user, os.environ.get("FA_SMTP_PASSWORD", ""))
                s.send_message(msg)
        return True
    except Exception as e:                      # the person is never told (they get the same answer either way)
        print("Mail error:", e)
        return False
