-- ==============================================================================
-- Idempotent Migration 002: Login Sessions & Password Reset Codes
-- Target Schema: diacaredb (safe to re-run)
-- The API also creates these tables when it starts, if its database user may create tables.
-- Everyone signed in before this release has to sign in again.
-- ==============================================================================
CREATE TABLE IF NOT EXISTS diacaredb.auth_sessions (
    id VARCHAR(36) PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES diacaredb.profiles(id) ON DELETE CASCADE,
    refresh_jti VARCHAR(36) NOT NULL,
    previous_jti VARCHAR(36),
    rotated_at TIMESTAMPTZ,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_diacaredb_auth_sessions_user_id ON diacaredb.auth_sessions(user_id);

CREATE TABLE IF NOT EXISTS diacaredb.password_reset_codes (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES diacaredb.profiles(id) ON DELETE CASCADE,
    code_hash VARCHAR(64) NOT NULL,
    attempts INT DEFAULT 0 NOT NULL,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_diacaredb_password_reset_codes_user_id ON diacaredb.password_reset_codes(user_id);
