-- 013_settings_social_auth_and_menus.sql
-- Persistencia para ajustes de 3 capas, cuentas sociales aisladas (Nivel 0),
-- buzón de regalos del Lobby y reportes de partidas In-Match.

CREATE TABLE IF NOT EXISTS user_settings (
    user_id TEXT PRIMARY KEY,
    payload JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS social_accounts (
    user_id TEXT PRIMARY KEY,
    auth_provider TEXT NOT NULL,
    provider_subject_id TEXT NOT NULL,
    payload JSONB NOT NULL,
    UNIQUE (auth_provider, provider_subject_id)
);

CREATE INDEX IF NOT EXISTS idx_social_accounts_provider_sub
    ON social_accounts (auth_provider, provider_subject_id);

CREATE TABLE IF NOT EXISTS menu_inbox_gifts (
    user_id TEXT NOT NULL,
    gift_id TEXT NOT NULL,
    tcg_id TEXT NOT NULL,
    claimed BOOLEAN NOT NULL DEFAULT FALSE,
    payload JSONB NOT NULL,
    PRIMARY KEY (user_id, gift_id)
);

CREATE INDEX IF NOT EXISTS idx_menu_inbox_gifts_user_tcg
    ON menu_inbox_gifts (user_id, tcg_id);

CREATE TABLE IF NOT EXISTS menu_match_reports (
    report_id TEXT PRIMARY KEY,
    game_id TEXT NOT NULL,
    tcg_id TEXT NOT NULL,
    reporter_user_id TEXT NOT NULL,
    reported_user_id TEXT NOT NULL,
    reason TEXT NOT NULL,
    details TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_menu_match_reports_game
    ON menu_match_reports (game_id);