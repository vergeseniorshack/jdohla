-- ============================================================================
-- Migración 005: Catálogos Versionados, Legalidad/Banlist y Liquidación Idempotente
-- ============================================================================

CREATE TABLE IF NOT EXISTS catalog_sets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tcg_id VARCHAR(32) NOT NULL CHECK (tcg_id IN ('duel_monsters', 'pokemon', 'magic')),
    external_set_id VARCHAR(80) NOT NULL,
    name VARCHAR(160) NOT NULL,
    release_date DATE,
    format_scope VARCHAR(64) NOT NULL DEFAULT 'standard',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    checksum VARCHAR(128) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tcg_id, external_set_id)
);

CREATE TABLE IF NOT EXISTS catalog_cards (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tcg_id VARCHAR(32) NOT NULL CHECK (tcg_id IN ('duel_monsters', 'pokemon', 'magic')),
    external_card_id VARCHAR(80) NOT NULL,
    set_id UUID REFERENCES catalog_sets(id) ON DELETE SET NULL,
    name VARCHAR(180) NOT NULL,
    rarity VARCHAR(24) NOT NULL,
    category VARCHAR(48) NOT NULL,
    color_identity JSONB NOT NULL DEFAULT '[]'::jsonb,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    checksum VARCHAR(128) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tcg_id, external_card_id)
);

CREATE TABLE IF NOT EXISTS catalog_card_legality (
    tcg_id VARCHAR(32) NOT NULL CHECK (tcg_id IN ('duel_monsters', 'pokemon', 'magic')),
    external_card_id VARCHAR(80) NOT NULL,
    format_id VARCHAR(64) NOT NULL,
    status VARCHAR(24) NOT NULL CHECK (status IN ('legal', 'restricted', 'limited', 'semi_limited', 'banned', 'rotated')),
    max_copies INT NOT NULL DEFAULT 4,
    effective_from TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    notes TEXT,
    PRIMARY KEY (tcg_id, external_card_id, format_id)
);

CREATE TABLE IF NOT EXISTS catalog_sync_runs (
    run_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tcg_id VARCHAR(32) NOT NULL CHECK (tcg_id IN ('duel_monsters', 'pokemon', 'magic')),
    source_name VARCHAR(80) NOT NULL,
    source_version VARCHAR(64) NOT NULL,
    sets_upserted INT NOT NULL DEFAULT 0,
    cards_upserted INT NOT NULL DEFAULT 0,
    legality_upserted INT NOT NULL DEFAULT 0,
    unchanged_skipped INT NOT NULL DEFAULT 0,
    status VARCHAR(24) NOT NULL DEFAULT 'completed',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS tcg_world_settlements (
    settlement_key VARCHAR(160) PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    tcg_id VARCHAR(32) NOT NULL CHECK (tcg_id IN ('duel_monsters', 'pokemon', 'magic')),
    room_id VARCHAR(120) NOT NULL,
    outcome VARCHAR(16) NOT NULL CHECK (outcome IN ('win', 'loss', 'draw')),
    payload_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_catalog_cards_tcg_set
    ON catalog_cards (tcg_id, set_id);

CREATE INDEX IF NOT EXISTS idx_catalog_legality_format
    ON catalog_card_legality (tcg_id, format_id, status);

CREATE INDEX IF NOT EXISTS idx_world_settlements_user_tcg
    ON tcg_world_settlements (user_id, tcg_id, created_at DESC);