-- FA Assistant memory: saved chat history and saved notes (things the person asked the assistant to remember).
-- Run this ONCE as root in Workbench, BEFORE you start the new main.py.
USE fa_hospital;

CREATE TABLE IF NOT EXISTS chat_message (
    message_id  BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id     INT UNSIGNED NOT NULL,
    role        ENUM('user','assistant') NOT NULL,
    content     TEXT NOT NULL,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (message_id),
    KEY ix_chat_user (user_id, message_id),
    CONSTRAINT fk_chat_user FOREIGN KEY (user_id) REFERENCES user_account (user_id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS assistant_note (
    note_id     INT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id     INT UNSIGNED NOT NULL,
    note        VARCHAR(300) NOT NULL,             -- e.g. "prefers morning appointments", "speaks Arabic"
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (note_id),
    KEY ix_note_user (user_id),
    CONSTRAINT fk_note_user FOREIGN KEY (user_id) REFERENCES user_account (user_id) ON DELETE CASCADE
) ENGINE=InnoDB;
