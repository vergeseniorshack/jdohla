-- ============================================================================
-- Migración 003: Capa Social Completa + Progresión, Ranked y Economía Multi-TCG
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. CAPA SOCIAL (Perfil ampliado, amigos, bloqueos, chat, vitrina y campana)
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS user_social_profiles (
    user_id UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    avatar_url TEXT NOT NULL DEFAULT '/static/avatars/default-duelist.svg',
    presence VARCHAR(24) NOT NULL DEFAULT 'online',
    activity_note VARCHAR(120),
    explicit_favorite_card JSONB,
    notification_preferences JSONB NOT NULL DEFAULT '{"muted_kinds": [], "notify_on_friend_online": false}'::jsonb,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS user_friendships (
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    friend_user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, friend_user_id),
    CHECK (user_id <> friend_user_id)
);

CREATE TABLE IF NOT EXISTS user_blocks (
    blocker_user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    blocked_user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (blocker_user_id, blocked_user_id),
    CHECK (blocker_user_id <> blocked_user_id)
);

CREATE TABLE IF NOT EXISTS social_invites (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    invite_type VARCHAR(16) NOT NULL, -- 'friend' | 'duel'
    from_user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    to_user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    tcg_id VARCHAR(32),
    status VARCHAR(16) NOT NULL DEFAULT 'pending', -- 'pending' | 'accepted' | 'declined'
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_social_invites_target ON social_invites (to_user_id, status);

CREATE TABLE IF NOT EXISTS friend_chat_messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    sender_user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    recipient_user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    content TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_friend_chat_pair ON friend_chat_messages (sender_user_id, recipient_user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS user_notifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    recipient_user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind VARCHAR(32) NOT NULL,
    title VARCHAR(140) NOT NULL,
    message TEXT NOT NULL,
    reference_id VARCHAR(80),
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_user_notifications_inbox ON user_notifications (recipient_user_id, is_read, created_at DESC);

CREATE TABLE IF NOT EXISTS user_trade_wishlist (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind VARCHAR(24) NOT NULL, -- 'trade_binder' | 'wishlist'
    tcg_id VARCHAR(32) NOT NULL,
    card_id VARCHAR(120) NOT NULL,
    card_name VARCHAR(140) NOT NULL,
    notes VARCHAR(240),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_trade_wishlist_user ON user_trade_wishlist (user_id, tcg_id, kind);

-- ----------------------------------------------------------------------------
-- 2. PROGRESIÓN, ECONOMÍA, RANKED Y SALAS MULTI-TCG (Yu-Gi-Oh!, Pokémon, Magic)
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS tcg_world_progress (
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    tcg_id VARCHAR(32) NOT NULL,
    stage INTEGER NOT NULL DEFAULT 1,
    active_character_id VARCHAR(64),
    current_win_streak INTEGER NOT NULL DEFAULT 0,
    wallet JSONB NOT NULL DEFAULT '{}'::jsonb,
    missions JSONB NOT NULL DEFAULT '[]'::jsonb,
    characters JSONB NOT NULL DEFAULT '{}'::jsonb,
    unlocked_trophies JSONB NOT NULL DEFAULT '[]'::jsonb,
    unlocked_titles JSONB NOT NULL DEFAULT '["Duelist"]'::jsonb,
    equipped_title VARCHAR(80) DEFAULT 'Duelist',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, tcg_id)
);

CREATE TABLE IF NOT EXISTS tcg_ranked_profiles (
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    tcg_id VARCHAR(32) NOT NULL,
    season_id VARCHAR(32) NOT NULL DEFAULT 'S1',
    tier VARCHAR(32) NOT NULL DEFAULT 'Rookie',
    division INTEGER NOT NULL DEFAULT 1,
    rank_label VARCHAR(48) NOT NULL DEFAULT 'Rookie 1',
    mmr INTEGER NOT NULL DEFAULT 1000,
    season_wins INTEGER NOT NULL DEFAULT 0,
    season_losses INTEGER NOT NULL DEFAULT 0,
    ranked_win_streak INTEGER NOT NULL DEFAULT 0,
    net_wins_in_division INTEGER NOT NULL DEFAULT 0,
    reached_top_rank BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, tcg_id, season_id)
);

CREATE INDEX IF NOT EXISTS idx_tcg_ranked_leaderboard ON tcg_ranked_profiles (tcg_id, season_id, mmr DESC);

CREATE TABLE IF NOT EXISTS tcg_duel_rooms (
    room_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tcg_id VARCHAR(32) NOT NULL,
    mode VARCHAR(24) NOT NULL, -- 'casual' | 'ranked' | 'ai_gate'
    duel_format VARCHAR(32) NOT NULL,
    starting_lp INTEGER NOT NULL DEFAULT 4000,
    player1_id VARCHAR(80) NOT NULL,
    player2_id VARCHAR(80) NOT NULL,
    is_ai_duel BOOLEAN NOT NULL DEFAULT FALSE,
    gate_level INTEGER,
    reward_multiplier INTEGER NOT NULL DEFAULT 1,
    status VARCHAR(24) NOT NULL DEFAULT 'active', -- 'active' | 'completed'
    winner_id VARCHAR(80),
    assessment_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_tcg_duel_rooms_players ON tcg_duel_rooms (tcg_id, status, created_at DESC);

CREATE TABLE IF NOT EXISTS tcg_user_collections (
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    tcg_id VARCHAR(32) NOT NULL,
    card_id VARCHAR(120) NOT NULL,
    copies_owned INTEGER NOT NULL DEFAULT 0 CHECK (copies_owned >= 0),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, tcg_id, card_id)
);

CREATE TABLE IF NOT EXISTS tcg_user_boxes (
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    tcg_id VARCHAR(32) NOT NULL,
    box_id VARCHAR(80) NOT NULL,
    remaining_pool JSONB NOT NULL DEFAULT '{}'::jsonb,
    resets_count INTEGER NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, tcg_id, box_id)
);

CREATE TABLE IF NOT EXISTS tcg_user_decks (
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    tcg_id VARCHAR(32) NOT NULL,
    deck_id VARCHAR(60) NOT NULL,
    name VARCHAR(80) NOT NULL,
    duel_format VARCHAR(32) NOT NULL,
    card_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    card_count INTEGER NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, tcg_id, deck_id)
);