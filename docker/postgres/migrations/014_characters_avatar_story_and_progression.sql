-- 014_characters_avatar_story_and_progression.sql
-- Progresión por TCG (Nivel 0 -> 30, barra de XP y Tomos), Avatar modular en 5 capas,
-- desbloqueo/interacción de personajes y progreso de misiones/capítulos de historia.

CREATE TABLE IF NOT EXISTS narrative_tcg_progress (
    user_id TEXT NOT NULL,
    tcg_id TEXT NOT NULL,
    current_level INTEGER NOT NULL DEFAULT 0 CHECK (current_level >= 0 AND current_level <= 30),
    current_rank_id TEXT NOT NULL,
    xp_in_current_level INTEGER NOT NULL DEFAULT 0 CHECK (xp_in_current_level >= 0),
    total_xp_earned BIGINT NOT NULL DEFAULT 0 CHECK (total_xp_earned >= 0),
    tomes_balance INTEGER NOT NULL DEFAULT 0 CHECK (tomes_balance >= 0),
    active_companion_character_id TEXT,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, tcg_id)
);

CREATE INDEX IF NOT EXISTS idx_narrative_progress_tcg_level
    ON narrative_tcg_progress (tcg_id, current_level DESC);

CREATE TABLE IF NOT EXISTS narrative_player_avatars (
    user_id TEXT NOT NULL,
    tcg_id TEXT NOT NULL,
    base_silhouette TEXT NOT NULL,
    expression TEXT NOT NULL DEFAULT 'neutral',
    outfit_id TEXT NOT NULL,
    frame_id TEXT NOT NULL,
    companion_or_relic_id TEXT NOT NULL,
    title_badge_id TEXT NOT NULL,
    unlocked_cosmetics JSONB NOT NULL DEFAULT '[]'::jsonb,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, tcg_id)
);

CREATE TABLE IF NOT EXISTS narrative_character_unlocks (
    user_id TEXT NOT NULL,
    tcg_id TEXT NOT NULL,
    character_id TEXT NOT NULL,
    unlocked_at_level INTEGER NOT NULL,
    affinity_points INTEGER NOT NULL DEFAULT 0 CHECK (affinity_points >= 0),
    interactions_count INTEGER NOT NULL DEFAULT 0 CHECK (interactions_count >= 0),
    unlocked_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, tcg_id, character_id)
);

CREATE TABLE IF NOT EXISTS narrative_mission_progress (
    user_id TEXT NOT NULL,
    tcg_id TEXT NOT NULL,
    mission_id TEXT NOT NULL,
    current_count INTEGER NOT NULL DEFAULT 0 CHECK (current_count >= 0),
    target_count INTEGER NOT NULL CHECK (target_count > 0),
    completed BOOLEAN NOT NULL DEFAULT FALSE,
    claimed BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, tcg_id, mission_id)
);

CREATE INDEX IF NOT EXISTS idx_narrative_missions_user_tcg
    ON narrative_mission_progress (user_id, tcg_id, completed, claimed);