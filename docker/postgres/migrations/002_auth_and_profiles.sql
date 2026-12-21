-- ============================================================================
-- Migración 002: Usuarios, Sesiones Seguras, Bóveda BYOK, Estadísticas y Rankings
-- ============================================================================

CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY,
    alias VARCHAR(24) NOT NULL UNIQUE,
    first_name VARCHAR(60) NOT NULL,
    last_name VARCHAR(60) NOT NULL,
    nationality CHAR(2) NOT NULL,
    birth_date DATE NOT NULL,
    email VARCHAR(254) NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    preferred_tcgs JSONB NOT NULL DEFAULT '["duel_monsters"]'::jsonb,
    preferred_language VARCHAR(8) NOT NULL DEFAULT 'es',
    timezone VARCHAR(64) NOT NULL DEFAULT 'UTC',
    email_verified BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    failed_login_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until TIMESTAMPTZ NULL,
    terms_accepted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    password_changed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_users_nationality ON users (nationality);
CREATE INDEX IF NOT EXISTS idx_users_email_lower ON users (LOWER(email));
CREATE INDEX IF NOT EXISTS idx_users_alias_lower ON users (LOWER(alias));

CREATE TABLE IF NOT EXISTS user_sessions (
    id UUID PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    refresh_token_hash VARCHAR(128) NOT NULL UNIQUE,
    ip_address VARCHAR(64) NULL,
    user_agent VARCHAR(256) NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_user_sessions_user_id ON user_sessions (user_id);

CREATE TABLE IF NOT EXISTS user_ai_credentials (
    id UUID PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    provider_id VARCHAR(32) NOT NULL,
    encrypted_api_key TEXT NOT NULL,
    masked_hint VARCHAR(32) NOT NULL,
    preferred_model VARCHAR(80) NULL,
    is_default BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, provider_id)
);

CREATE TABLE IF NOT EXISTS user_tcg_rankings (
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    tcg_id VARCHAR(32) NOT NULL,
    elo_rating INTEGER NOT NULL DEFAULT 1200,
    wins INTEGER NOT NULL DEFAULT 0,
    losses INTEGER NOT NULL DEFAULT 0,
    draws INTEGER NOT NULL DEFAULT 0,
    current_streak INTEGER NOT NULL DEFAULT 0,
    best_streak INTEGER NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, tcg_id)
);

CREATE INDEX IF NOT EXISTS idx_user_tcg_rankings_elo ON user_tcg_rankings (tcg_id, elo_rating DESC);

CREATE TABLE IF NOT EXISTS user_card_usage_stats (
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    tcg_id VARCHAR(32) NOT NULL,
    card_id VARCHAR(64) NOT NULL,
    card_name VARCHAR(120) NOT NULL,
    times_in_deck INTEGER NOT NULL DEFAULT 0,
    times_played INTEGER NOT NULL DEFAULT 0,
    wins_when_played INTEGER NOT NULL DEFAULT 0,
    losses_when_played INTEGER NOT NULL DEFAULT 0,
    last_played_at TIMESTAMPTZ NULL,
    PRIMARY KEY (user_id, tcg_id, card_id)
);