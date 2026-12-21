-- 011_security_idempotency_and_locks.sql
-- Phase B Security: API Idempotency Records & JSONB Payload Bounds

CREATE TABLE IF NOT EXISTS api_idempotency_records (
    scope VARCHAR(80) NOT NULL,
    idempotency_key VARCHAR(128) NOT NULL,
    actor_id VARCHAR(64) NOT NULL,
    payload_hash VARCHAR(64) NOT NULL,
    response_body JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '24 hours'),
    PRIMARY KEY (scope, idempotency_key)
);

CREATE INDEX IF NOT EXISTS idx_api_idempotency_expires
    ON api_idempotency_records(expires_at);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'chk_p2p_offers_bundle_bounds'
    ) THEN
        ALTER TABLE p2p_trade_offers
            ADD CONSTRAINT chk_p2p_offers_bundle_bounds
            CHECK (
                jsonb_typeof(offered_cards) = 'array'
                AND jsonb_typeof(requested_cards) = 'array'
                AND jsonb_array_length(offered_cards) <= 50
                AND jsonb_array_length(requested_cards) <= 50
            );
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'chk_p2p_loans_deck_bounds'
    ) THEN
        ALTER TABLE p2p_deck_loans
            ADD CONSTRAINT chk_p2p_loans_deck_bounds
            CHECK (
                jsonb_typeof(deck_cards) = 'array'
                AND jsonb_array_length(deck_cards) <= 250
            );
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'chk_trn_reg_deck_bounds'
    ) THEN
        ALTER TABLE tournament_registrations
            ADD CONSTRAINT chk_trn_reg_deck_bounds
            CHECK (
                jsonb_typeof(locked_deck_cards) = 'array'
                AND jsonb_array_length(locked_deck_cards) <= 250
            );
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'chk_draft_cube_bounds'
    ) THEN
        ALTER TABLE draft_rooms
            ADD CONSTRAINT chk_draft_cube_bounds
            CHECK (
                jsonb_typeof(cube_pool) = 'array'
                AND jsonb_array_length(cube_pool) <= 2000
            );
    END IF;
END $$;