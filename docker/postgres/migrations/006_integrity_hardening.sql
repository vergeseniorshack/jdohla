-- ============================================================================
-- Migración 006: Endurecimiento de Integridad, Unicidad y Trazabilidad de Reglas
-- ============================================================================

-- 1. Restricciones CHECK uniformes para tcg_id en tablas de 002 y 003
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_user_tcg_rankings_tcg_id') THEN
        ALTER TABLE user_tcg_rankings
            ADD CONSTRAINT chk_user_tcg_rankings_tcg_id
            CHECK (tcg_id IN ('duel_monsters', 'pokemon', 'magic'));
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_user_card_usage_stats_tcg_id') THEN
        ALTER TABLE user_card_usage_stats
            ADD CONSTRAINT chk_user_card_usage_stats_tcg_id
            CHECK (tcg_id IN ('duel_monsters', 'pokemon', 'magic'));
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_tcg_world_progress_tcg_id') THEN
        ALTER TABLE tcg_world_progress
            ADD CONSTRAINT chk_tcg_world_progress_tcg_id
            CHECK (tcg_id IN ('duel_monsters', 'pokemon', 'magic'));
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_tcg_ranked_profiles_tcg_id') THEN
        ALTER TABLE tcg_ranked_profiles
            ADD CONSTRAINT chk_tcg_ranked_profiles_tcg_id
            CHECK (tcg_id IN ('duel_monsters', 'pokemon', 'magic'));
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_tcg_duel_rooms_tcg_id') THEN
        ALTER TABLE tcg_duel_rooms
            ADD CONSTRAINT chk_tcg_duel_rooms_tcg_id
            CHECK (tcg_id IN ('duel_monsters', 'pokemon', 'magic'));
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_tcg_user_collections_tcg_id') THEN
        ALTER TABLE tcg_user_collections
            ADD CONSTRAINT chk_tcg_user_collections_tcg_id
            CHECK (tcg_id IN ('duel_monsters', 'pokemon', 'magic'));
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_tcg_user_boxes_tcg_id') THEN
        ALTER TABLE tcg_user_boxes
            ADD CONSTRAINT chk_tcg_user_boxes_tcg_id
            CHECK (tcg_id IN ('duel_monsters', 'pokemon', 'magic'));
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_tcg_user_decks_tcg_id') THEN
        ALTER TABLE tcg_user_decks
            ADD CONSTRAINT chk_tcg_user_decks_tcg_id
            CHECK (tcg_id IN ('duel_monsters', 'pokemon', 'magic'));
    END IF;
END $$;

-- 2. Unicidad en wishlist / trade binder para evitar duplicados por reintentos
CREATE UNIQUE INDEX IF NOT EXISTS uq_trade_wishlist_user_kind_card
    ON user_trade_wishlist (user_id, kind, tcg_id, card_id);

-- 3. Evitar pares de amistad duplicados en sentido inverso (A,B) vs (B,A)
CREATE UNIQUE INDEX IF NOT EXISTS uq_user_friendships_unordered_pair
    ON user_friendships (LEAST(user_id, friend_user_id), GREATEST(user_id, friend_user_id));

-- 4. Unicidad compuesta para cruzar (tcg_id, id) en catalog_sets si se requiere en FKs futuras
CREATE UNIQUE INDEX IF NOT EXISTS uq_catalog_sets_tcg_id_uuid
    ON catalog_sets (tcg_id, id);

-- 5. Trazabilidad de ruleset_version, formato y sesión en tcg_world_settlements
ALTER TABLE tcg_world_settlements
    ADD COLUMN IF NOT EXISTS ruleset_version VARCHAR(64) NOT NULL DEFAULT 'baseline',
    ADD COLUMN IF NOT EXISTS format_id VARCHAR(64) NOT NULL DEFAULT 'standard',
    ADD COLUMN IF NOT EXISTS session_game_id VARCHAR(80);

CREATE INDEX IF NOT EXISTS idx_world_settlements_ruleset
    ON tcg_world_settlements (tcg_id, format_id, ruleset_version);