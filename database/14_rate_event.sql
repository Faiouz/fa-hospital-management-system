-- Rate limits that survive a restart of the app (login tries, sign-ups, assistant messages).
-- Run this ONCE as root in Workbench, BEFORE you start the new main.py.
USE fa_hospital;

CREATE TABLE IF NOT EXISTS rate_event (
    event_id   BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    kind       VARCHAR(20)  NOT NULL,               -- login_fail, signup, chat
    subject    VARCHAR(120) NOT NULL DEFAULT '',    -- the email/phone tried, or the user id (empty = not used)
    ip         VARCHAR(45)  NOT NULL DEFAULT '',    -- address of the computer (IPv4 or IPv6)
    created_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (event_id),
    KEY ix_rate_subject (kind, subject, created_at),
    KEY ix_rate_ip      (kind, ip, created_at)
) ENGINE=InnoDB;
