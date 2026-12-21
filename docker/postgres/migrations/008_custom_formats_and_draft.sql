-- 008_custom_formats_and_draft.sql
-- Custom Rulesets, Cube, Booster Draft & Sealed Rooms (Multi-TCG)

CREATE TABLE IF NOT EXISTS custom_rulesets (
    ruleset_id VARCHAR(64) PRIMARY KEY,
    tcg_id VARCHAR(32) NOT NULL,
    name VARCHAR(120) NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    min_deck_size INTEGER NOT NULL CHECK (min_deck_size >= 1),
    max_deck_size INTEGER NOT NULL CHECK (max_deck_size >= min_deck_size),
    max_copies_per_card INTEGER NOT NULL CHECK (max_copies_per_card >= 1),
    singleton BOOLEAN NOT NULL DEFAULT FALSE,
    allowed_rarities JSONB NOT NULL DEFAULT '[]'::jsonb,
    banned_cards JSONB NOT NULL DEFAULT '[]'::jsonb,
    restricted_cards JSONB NOT NULL DEFAULT '{}'::jsonb,
    starting_life INTEGER,
    prize_cards INTEGER,
    created_by VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'chk_custom_rulesets_tcg_id'
    ) THEN
        ALTER TABLE custom_rulesets
            ADD CONSTRAINT chk_custom_rulesets_tcg_id
            CHECK (tcg_id IN ('duel_monsters', 'pokemon', 'magic', 'generic'));
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_custom_rulesets_tcg
    ON custom_rulesets(tcg_id, created_at DESC);

CREATE TABLE IF NOT EXISTS draft_rooms (
    room_id VARCHAR(64) PRIMARY KEY,
    tcg_id VARCHAR(32) NOT NULL,
    mode VARCHAR(24) NOT NULL CHECK (mode IN ('booster_draft', 'cube_draft', 'sealed')),
    status VARCHAR(24) NOT NULL CHECK (status IN ('waiting', 'drafting', 'deckbuilding', 'completed')),
    ruleset_id VARCHAR(64) REFERENCES custom_rulesets(ruleset_id) ON DELETE SET NULL,
    host_user_id VARCHAR(64) NOT NULL,
    max_seats INTEGER NOT NULL CHECK (max_seats BETWEEN 2 AND 16),
    packs_per_player INTEGER NOT NULL CHECK (packs_per_player BETWEEN 1 AND 12),
    pack_size INTEGER NOT NULL CHECK (pack_size BETWEEN 1 AND 30),
    current_pack_number INTEGER NOT NULL DEFAULT 0,
    pick_number_in_pack INTEGER NOT NULL DEFAULT 0,
    cube_pool JSONB NOT NULL DEFAULT '[]'::jsonb,
    unopened_packs JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'chk_draft_rooms_tcg_id'
    ) THEN
        ALTER TABLE draft_rooms
            ADD CONSTRAINT chk_draft_rooms_tcg_id
            CHECK (tcg_id IN ('duel_monsters', 'pokemon', 'magic', 'generic'));
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_draft_rooms_tcg_status
    ON draft_rooms(tcg_id, status, created_at DESC);

CREATE TABLE IF NOT EXISTS draft_seats (
    room_id VARCHAR(64) NOT NULL REFERENCES draft_rooms(room_id) ON DELETE CASCADE,
    seat_number INTEGER NOT NULL CHECK (seat_number >= 0),
    user_id VARCHAR(64) NOT NULL,
    is_bot BOOLEAN NOT NULL DEFAULT FALSE,
    active_pack JSONB NOT NULL DEFAULT '[]'::jsonb,
    pending_choice VARCHAR(120),
    drafted_pool JSONB NOT NULL DEFAULT '[]'::jsonb,
    submitted_deck JSONB,
    PRIMARY KEY (room_id, seat_number),
    CONSTRAINT uq_draft_seats_room_user UNIQUE (room_id, user_id)
);

CREATE TABLE IF NOT EXISTS draft_picks (
    id BIGSERIAL PRIMARY KEY,
    room_id VARCHAR(64) NOT NULL REFERENCES draft_rooms(room_id) ON DELETE CASCADE,
    user_id VARCHAR(64) NOT NULL,
    seat_number INTEGER NOT NULL,
    pack_number INTEGER NOT NULL CHECK (pack_number >= 1),
    pick_number INTEGER NOT NULL CHECK (pick_number >= 1),
    card_id VARCHAR(120) NOT NULL,
    picked_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_draft_picks_room_order
    ON draft_picks(room_id, pack_number, pick_number);