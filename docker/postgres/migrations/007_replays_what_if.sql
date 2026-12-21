-- 007_replays_what_if.sql
-- Interactive Replays & "What-If" Branching Snapshots (Multi-TCG)

CREATE TABLE IF NOT EXISTS duel_turn_snapshots (
    id BIGSERIAL PRIMARY KEY,
    game_id VARCHAR(80) NOT NULL REFERENCES duel_sessions(game_id) ON DELETE CASCADE,
    tcg_id VARCHAR(32) NOT NULL,
    step_index INTEGER NOT NULL CHECK (step_index >= 0),
    turn_number INTEGER NOT NULL CHECK (turn_number >= 0),
    phase VARCHAR(48) NOT NULL,
    active_player_id VARCHAR(64) NOT NULL,
    state_snapshot JSONB NOT NULL,
    narration_snapshot JSONB NOT NULL DEFAULT '[]'::jsonb,
    parent_game_id VARCHAR(80),
    branched_from_step INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_duel_turn_snapshots_game_step UNIQUE (game_id, step_index)
);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'chk_duel_turn_snapshots_tcg_id'
    ) THEN
        ALTER TABLE duel_turn_snapshots
            ADD CONSTRAINT chk_duel_turn_snapshots_tcg_id
            CHECK (tcg_id IN ('duel_monsters', 'pokemon', 'magic', 'generic'));
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_duel_turn_snapshots_game_turn
    ON duel_turn_snapshots(game_id, turn_number, step_index);

CREATE INDEX IF NOT EXISTS idx_duel_turn_snapshots_parent
    ON duel_turn_snapshots(parent_game_id)
    WHERE parent_game_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS duel_what_if_branches (
    branch_game_id VARCHAR(80) PRIMARY KEY REFERENCES duel_sessions(game_id) ON DELETE CASCADE,
    source_game_id VARCHAR(80) NOT NULL REFERENCES duel_sessions(game_id) ON DELETE CASCADE,
    tcg_id VARCHAR(32) NOT NULL,
    branched_at_step INTEGER NOT NULL CHECK (branched_at_step >= 0),
    branched_at_turn INTEGER NOT NULL CHECK (branched_at_turn >= 0),
    label VARCHAR(120) NOT NULL DEFAULT 'What-If Line',
    created_by VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'chk_duel_what_if_branches_tcg_id'
    ) THEN
        ALTER TABLE duel_what_if_branches
            ADD CONSTRAINT chk_duel_what_if_branches_tcg_id
            CHECK (tcg_id IN ('duel_monsters', 'pokemon', 'magic', 'generic'));
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_duel_what_if_source
    ON duel_what_if_branches(source_game_id, branched_at_step);