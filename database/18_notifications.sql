-- In-app notifications (the bell icon): a doctor is told when a lab result is ready,
-- a pharmacist is told when a new prescription arrives.
-- Run this ONCE as root in Workbench, BEFORE you start the new main.py.
-- (If you forget, the app still works: it just shows no notifications.)
USE fa_hospital;

CREATE TABLE IF NOT EXISTS notification (
    notification_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id         INT UNSIGNED NOT NULL,               -- who receives it (one row per person)
    kind            VARCHAR(20)  NOT NULL,               -- 'lab_result' or 'new_rx'
    message         VARCHAR(200) NOT NULL,               -- never holds the result text, doses or notes
    link            VARCHAR(60)  NOT NULL DEFAULT '',    -- the page to open when it is clicked
    is_read         BOOLEAN      NOT NULL DEFAULT FALSE,
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (notification_id),
    KEY ix_notification_user (user_id, is_read, notification_id),
    CONSTRAINT fk_notification_user FOREIGN KEY (user_id) REFERENCES user_account (user_id) ON DELETE CASCADE
) ENGINE=InnoDB;
