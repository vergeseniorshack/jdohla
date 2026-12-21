-- 010_guilds_and_swiss_tournaments.sql
-- Clans / Local Game Stores (LGS) & Swiss Tournaments with Decklist Lock (Multi-TCG)

CREATE TABLE IF NOT EXISTS tcg_guilds (
    guild_id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    tag VARCHAR(12) NOT NULL UNIQUE,
    kind VARCHAR(16) NOT NULL CHECK (kind IN ('clan', 'lgs')),
    primary_tcg_id VARCHAR(32) NOT NULL,
    region VARCHAR(64) NOT NULL DEFAULT 'GLOBAL',
    description TEXT NOT NULL DEFAULT '',
    owner_user_id VARCHAR(64) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'chk_tcg_guilds_tcg_id'
    ) THEN
        ALTER TABLE tcg_guilds
            ADD CONSTRAINT chk_tcg_guilds_tcg_id
            CHECK (primary_tcg_id IN ('duel_monsters', 'pokemon', 'magic', 'generic'));
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_tcg_guilds_kind_tcg
    ON tcg_guilds(kind, primary_tcg_id, region);

CREATE TABLE IF NOT EXISTS tcg_guild_members (
    guild_id VARCHAR(64) NOT NULL REFERENCES tcg_guilds(guild_id) ON DELETE CASCADE,
    user_id VARCHAR(64) NOT NULL,
    role VARCHAR(24) NOT NULL CHECK (role IN ('leader', 'officer', 'member')),
    joined_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (guild_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_tcg_guild_members_user
    ON tcg_guild_members(user_id);

CREATE TABLE IF NOT EXISTS swiss_tournaments (
    tournament_id VARCHAR(64) PRIMARY KEY,
    tcg_id VARCHAR(32) NOT NULL,
    guild_id VARCHAR(64) REFERENCES tcg_guilds(guild_id) ON DELETE SET NULL,
    name VARCHAR(140) NOT NULL,
    organizer_user_id VARCHAR(64) NOT NULL,
    format_id VARCHAR(64) NOT NULL DEFAULT 'standard',
    status VARCHAR(24) NOT NULL CHECK (status IN ('registration', 'swiss', 'top_cut', 'completed')),
    max_players INTEGER NOT NULL CHECK (max_players BETWEEN 2 AND 512),
    swiss_rounds INTEGER NOT NULL CHECK (swiss_rounds BETWEEN 1 AND 15),
    top_cut_size INTEGER NOT NULL DEFAULT 0 CHECK (top_cut_size IN (0, 2, 4, 8)),
    current_round INTEGER NOT NULL DEFAULT 0,
    min_deck_size INTEGER NOT NULL CHECK (min_deck_size >= 1),
    max_deck_size INTEGER NOT NULL CHECK (max_deck_size >= min_deck_size),
    max_copies_per_card INTEGER NOT NULL CHECK (max_copies_per_card >= 1),
    banned_cards JSONB NOT NULL DEFAULT '[]'::jsonb,
    rotated_cards JSONB NOT NULL DEFAULT '[]'::jsonb,
    champion_user_id VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'chk_swiss_tournaments_tcg_id'
    ) THEN
        ALTER TABLE swiss_tournaments
            ADD CONSTRAINT chk_swiss_tournaments_tcg_id
            CHECK (tcg_id IN ('duel_monsters', 'pokemon', 'magic', 'generic'));
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_swiss_tournaments_tcg_status
    ON swiss_tournaments(tcg_id, status, created_at DESC);

CREATE TABLE IF NOT EXISTS tournament_registrations (
    tournament_id VARCHAR(64) NOT NULL REFERENCES swiss_tournaments(tournament_id) ON DELETE CASCADE,
    user_id VARCHAR(64) NOT NULL,
    guild_id VARCHAR(64) REFERENCES tcg_guilds(guild_id) ON DELETE SET NULL,
    archetype_name VARCHAR(120) NOT NULL DEFAULT 'Rogue',
    locked_deck_cards JSONB NOT NULL DEFAULT '[]'::jsonb,
    decklist_hash VARCHAR(64) NOT NULL,
    dropped BOOLEAN NOT NULL DEFAULT FALSE,
    registered_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (tournament_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_tournament_registrations_archetype
    ON tournament_registrations(tournament_id, archetype_name);

CREATE TABLE IF NOT EXISTS tournament_pairings (
    pairing_id VARCHAR(64) PRIMARY KEY,
    tournament_id VARCHAR(64) NOT NULL REFERENCES swiss_tournaments(tournament_id) ON DELETE CASCADE,
    round_number INTEGER NOT NULL CHECK (round_number >= 1),
    stage VARCHAR(16) NOT NULL CHECK (stage IN ('swiss', 'top_cut')),
    table_number INTEGER NOT NULL CHECK (table_number >= 1),
    player1_user_id VARCHAR(64) NOT NULL,
    player2_user_id VARCHAR(64),
    is_bye BOOLEAN NOT NULL DEFAULT FALSE,
    player1_games INTEGER NOT NULL DEFAULT 0 CHECK (player1_games >= 0),
    player2_games INTEGER NOT NULL DEFAULT 0 CHECK (player2_games >= 0),
    draws INTEGER NOT NULL DEFAULT 0 CHECK (draws >= 0),
    winner_user_id VARCHAR(64),
    is_draw BOOLEAN NOT NULL DEFAULT FALSE,
    status VARCHAR(16) NOT NULL CHECK (status IN ('pending', 'completed')),
    settlement_key VARCHAR(140) NOT NULL UNIQUE,
    reported_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_tournament_pairings_round
    ON tournament_pairings(tournament_id, round_number, table_number);