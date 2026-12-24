CREATE TABLE IF NOT EXISTS users (
    id         SERIAL PRIMARY KEY,
    username   VARCHAR(50) NOT NULL UNIQUE,
    password   TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS sessions (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TIMESTAMP NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS games (
    game_id         UUID PRIMARY KEY,
    user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    player          INTEGER NOT NULL CHECK (player IN (0, 1)),
    cells           JSONB NOT NULL CHECK (jsonb_array_length(cells) = 9),
    game_running    BOOLEAN NOT NULL,
    winning_pattern JSONB CHECK (winning_pattern IS NULL OR jsonb_array_length(winning_pattern) = 3)
);
CREATE INDEX IF NOT EXISTS idx_games_user_id ON games(user_id);

CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions(user_id);


CREATE TABLE IF NOT EXISTS login_attempts (
    id         BIGSERIAL PRIMARY KEY,
    username   VARCHAR(50) NOT NULL,
    ip         TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT (NOW() AT TIME ZONE 'UTC')
);
CREATE INDEX IF NOT EXISTS idx_login_attempts_username ON login_attempts(username, created_at);
CREATE INDEX IF NOT EXISTS idx_login_attempts_ip ON login_attempts(ip, created_at);
ALTER TABLE login_attempts ADD COLUMN IF NOT EXISTS kind TEXT NOT NULL DEFAULT 'login';

-- login_attempts は回数制限の判定用の一時データ（監査ログではない）。
-- 古い行は purge_login_attempts.py（既定 7 日）で定期的に削除する。
-- 削除は created_at だけで絞り込むため、専用のインデックスを付ける。
CREATE INDEX IF NOT EXISTS idx_login_attempts_created_at ON login_attempts(created_at);
