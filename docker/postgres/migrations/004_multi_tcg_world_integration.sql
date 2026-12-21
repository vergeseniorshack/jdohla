-- ============================================================================
-- Migración 004: Integración Multi-TCG (World Router, Sesiones y Rankings)
-- ============================================================================

ALTER TABLE user_social_profiles
    ADD COLUMN IF NOT EXISTS active_tcg VARCHAR(32) NOT NULL DEFAULT 'duel_monsters';

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'chk_user_social_active_tcg'
    ) THEN
        ALTER TABLE user_social_profiles
            ADD CONSTRAINT chk_user_social_active_tcg
            CHECK (active_tcg IN ('duel_monsters', 'pokemon', 'magic'));
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_user_social_active_tcg
    ON user_social_profiles (active_tcg);

ALTER TABLE tcg_duel_rooms
    ADD COLUMN IF NOT EXISTS session_game_id VARCHAR(80)
    REFERENCES duel_sessions(game_id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_tcg_duel_rooms_session_game
    ON tcg_duel_rooms (session_game_id);