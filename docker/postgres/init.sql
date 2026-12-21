-- ============================================================================
-- Card TCG IA — Esquema Relacional Base + Memoria & Telemetría IA (PostgreSQL 17)
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ----------------------------------------------------------------------------
-- 1. TABLAS NÚCLEO DEL HUB Y MOTOR MULTI-TCG
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS players (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username VARCHAR(64) UNIQUE NOT NULL,
    display_name VARCHAR(120) NOT NULL,
    favorite_tcg VARCHAR(32) NOT NULL DEFAULT 'duel_monsters',
    stats JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS decks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    player_id UUID REFERENCES players(id) ON DELETE CASCADE,
    tcg_id VARCHAR(32) NOT NULL,
    format_name VARCHAR(64) NOT NULL DEFAULT 'standard',
    name VARCHAR(120) NOT NULL,
    cards JSONB NOT NULL DEFAULT '[]'::jsonb,
    is_valid BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS duel_sessions (
    game_id VARCHAR(80) PRIMARY KEY,
    tcg_id VARCHAR(32) NOT NULL,
    turn_number INTEGER NOT NULL DEFAULT 1,
    current_phase VARCHAR(48) NOT NULL,
    active_player_id VARCHAR(64) NOT NULL,
    winner_player_id VARCHAR(64),
    victory_reason TEXT,
    state_snapshot JSONB NOT NULL,
    narration_log JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS tournaments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(140) NOT NULL,
    tcg_id VARCHAR(32) NOT NULL,
    format_name VARCHAR(64) NOT NULL DEFAULT 'standard',
    status VARCHAR(32) NOT NULL DEFAULT 'draft',
    standings JSONB NOT NULL DEFAULT '[]'::jsonb,
    rounds JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ----------------------------------------------------------------------------
-- 2. TABLAS DE MEMORIA ADAPTATIVA Y APRENDIZAJE DEL ASISTENTE IA
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS ai_player_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    player_key VARCHAR(80) NOT NULL,
    tcg_id VARCHAR(32) NOT NULL,
    playstyle VARCHAR(48) NOT NULL DEFAULT 'balanced',
    matches_analyzed INTEGER NOT NULL DEFAULT 0,
    wins_count INTEGER NOT NULL DEFAULT 0,
    draws_count INTEGER NOT NULL DEFAULT 0,
    suggestions_offered INTEGER NOT NULL DEFAULT 0,
    suggestions_followed INTEGER NOT NULL DEFAULT 0,
    preferred_archetypes JSONB NOT NULL DEFAULT '[]'::jsonb,
    recurring_mistakes JSONB NOT NULL DEFAULT '[]'::jsonb,
    tactical_strengths JSONB NOT NULL DEFAULT '[]'::jsonb,
    win_rate NUMERIC(5, 2) NOT NULL DEFAULT 0.00,
    summary_memo TEXT NOT NULL DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_ai_player_tcg UNIQUE (player_key, tcg_id)
);

CREATE TABLE IF NOT EXISTS ai_opponent_scouting (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    player_key VARCHAR(80) NOT NULL,
    opponent_key VARCHAR(80) NOT NULL,
    tcg_id VARCHAR(32) NOT NULL,
    encounters INTEGER NOT NULL DEFAULT 0,
    wins_against INTEGER NOT NULL DEFAULT 0,
    losses_against INTEGER NOT NULL DEFAULT 0,
    draws_against INTEGER NOT NULL DEFAULT 0,
    detected_archetype VARCHAR(80) NOT NULL DEFAULT 'unknown',
    aggression_score NUMERIC(4, 2) NOT NULL DEFAULT 0.50,
    observed_patterns JSONB NOT NULL DEFAULT '[]'::jsonb,
    key_threat_cards JSONB NOT NULL DEFAULT '[]'::jsonb,
    counter_strategy TEXT NOT NULL DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_ai_scouting_pair UNIQUE (player_key, opponent_key, tcg_id)
);

CREATE TABLE IF NOT EXISTS ai_tournament_insights (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tournament_key VARCHAR(80) NOT NULL,
    player_key VARCHAR(80) NOT NULL,
    tcg_id VARCHAR(32) NOT NULL,
    round_number INTEGER NOT NULL DEFAULT 1,
    deck_archetype VARCHAR(80) NOT NULL DEFAULT 'custom',
    opponent_archetype VARCHAR(80) NOT NULL DEFAULT 'unknown',
    result VARCHAR(16) NOT NULL DEFAULT 'pending',
    mvp_cards JSONB NOT NULL DEFAULT '[]'::jsonb,
    underperforming_cards JSONB NOT NULL DEFAULT '[]'::jsonb,
    sideboard_recommendations JSONB NOT NULL DEFAULT '[]'::jsonb,
    coach_notes TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ----------------------------------------------------------------------------
-- 3. TELEMETRÍA DE TOKENS, LATENCIA Y PROVEEDORES / AGENTES EXTERNOS
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS ai_telemetry (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    game_id VARCHAR(80),
    tcg_id VARCHAR(32) NOT NULL,
    provider_id VARCHAR(40) NOT NULL,
    model_id VARCHAR(80) NOT NULL,
    agent_connector VARCHAR(48) NOT NULL DEFAULT 'none',
    interaction_mode VARCHAR(40) NOT NULL,
    prompt_tokens INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    cached_tokens INTEGER NOT NULL DEFAULT 0,
    reasoning_tokens INTEGER NOT NULL DEFAULT 0,
    total_tokens INTEGER NOT NULL DEFAULT 0,
    estimated_cost_usd NUMERIC(10, 6) NOT NULL DEFAULT 0.000000,
    latency_ms NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    fallback_triggered BOOLEAN NOT NULL DEFAULT FALSE,
    fallback_reason VARCHAR(120),
    orb_state VARCHAR(40) NOT NULL DEFAULT 'idle',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Migraciones idempotentes para contenedores existentes con volúmenes previos
ALTER TABLE ai_player_profiles ADD COLUMN IF NOT EXISTS wins_count INTEGER NOT NULL DEFAULT 0;
ALTER TABLE ai_player_profiles ADD COLUMN IF NOT EXISTS draws_count INTEGER NOT NULL DEFAULT 0;
ALTER TABLE ai_opponent_scouting ADD COLUMN IF NOT EXISTS draws_against INTEGER NOT NULL DEFAULT 0;

-- Índices para consultas rápidas desde la API y paneles de estadísticas
CREATE INDEX IF NOT EXISTS idx_decks_tcg_id ON decks(tcg_id);
CREATE INDEX IF NOT EXISTS idx_duel_sessions_tcg_id ON duel_sessions(tcg_id);
CREATE INDEX IF NOT EXISTS idx_ai_profiles_player_tcg ON ai_player_profiles(player_key, tcg_id);
CREATE INDEX IF NOT EXISTS idx_ai_scouting_lookup ON ai_opponent_scouting(player_key, tcg_id);
CREATE INDEX IF NOT EXISTS idx_ai_tournament_lookup ON ai_tournament_insights(tournament_key, player_key);
CREATE INDEX IF NOT EXISTS idx_ai_telemetry_provider ON ai_telemetry(provider_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_ai_telemetry_game ON ai_telemetry(game_id);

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

CREATE TABLE IF NOT EXISTS duel_sessions (
    game_id VARCHAR(80) PRIMARY KEY,
    tcg_id VARCHAR(32) NOT NULL CHECK (tcg_id IN ('duel_monsters', 'pokemon', 'magic')),
    payload_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);