-- One-time links for "Forgot password". Run this ONCE as root in Workbench, BEFORE you start the new main.py.
-- Only a hash of the link's secret is stored, so nobody who reads the database can use the links.
USE fa_hospital;

CREATE TABLE IF NOT EXISTS password_reset (
    reset_id   BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id    INT UNSIGNED NOT NULL,
    token_hash CHAR(64)     NOT NULL,                       -- SHA-256 of the secret in the emailed link
    expires_at DATETIME     NOT NULL,
    used_at    DATETIME     NULL,
    created_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ip         VARCHAR(45)  NOT NULL DEFAULT '',
    PRIMARY KEY (reset_id),
    UNIQUE KEY uq_reset_token (token_hash),
    KEY ix_reset_user (user_id, used_at),
    CONSTRAINT fk_reset_user FOREIGN KEY (user_id) REFERENCES user_account (user_id) ON DELETE CASCADE
) ENGINE=InnoDB;
