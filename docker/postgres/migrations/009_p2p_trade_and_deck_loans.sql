-- 009_p2p_trade_and_deck_loans.sql
-- Atomic P2P Card Trading (Escrow) & Temporary Deck Lending (Multi-TCG)

CREATE TABLE IF NOT EXISTS p2p_trade_inventories (
    user_id VARCHAR(64) NOT NULL,
    tcg_id VARCHAR(32) NOT NULL,
    card_id VARCHAR(120) NOT NULL,
    rarity VARCHAR(32) NOT NULL DEFAULT 'common',
    owned_qty INTEGER NOT NULL DEFAULT 0 CHECK (owned_qty >= 0),
    locked_qty INTEGER NOT NULL DEFAULT 0 CHECK (locked_qty >= 0 AND locked_qty <= owned_qty),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, tcg_id, card_id)
);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'chk_p2p_trade_inventories_tcg_id'
    ) THEN
        ALTER TABLE p2p_trade_inventories
            ADD CONSTRAINT chk_p2p_trade_inventories_tcg_id
            CHECK (tcg_id IN ('duel_monsters', 'pokemon', 'magic', 'generic'));
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_p2p_inventories_user_tcg
    ON p2p_trade_inventories(user_id, tcg_id);

CREATE TABLE IF NOT EXISTS p2p_trade_offers (
    offer_id VARCHAR(64) PRIMARY KEY,
    tcg_id VARCHAR(32) NOT NULL,
    proposer_user_id VARCHAR(64) NOT NULL,
    recipient_user_id VARCHAR(64) NOT NULL,
    offered_cards JSONB NOT NULL DEFAULT '[]'::jsonb,
    requested_cards JSONB NOT NULL DEFAULT '[]'::jsonb,
    enforce_rarity_parity BOOLEAN NOT NULL DEFAULT TRUE,
    status VARCHAR(24) NOT NULL CHECK (status IN ('pending', 'accepted', 'cancelled', 'rejected', 'expired')),
    note VARCHAR(240) NOT NULL DEFAULT '',
    expires_at TIMESTAMPTZ NOT NULL,
    resolved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_p2p_trade_distinct_users CHECK (proposer_user_id <> recipient_user_id)
);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'chk_p2p_trade_offers_tcg_id'
    ) THEN
        ALTER TABLE p2p_trade_offers
            ADD CONSTRAINT chk_p2p_trade_offers_tcg_id
            CHECK (tcg_id IN ('duel_monsters', 'pokemon', 'magic', 'generic'));
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_p2p_offers_recipient_status
    ON p2p_trade_offers(recipient_user_id, status, expires_at);

CREATE INDEX IF NOT EXISTS idx_p2p_offers_proposer_status
    ON p2p_trade_offers(proposer_user_id, status, created_at DESC);

CREATE TABLE IF NOT EXISTS p2p_deck_loans (
    loan_id VARCHAR(64) PRIMARY KEY,
    tcg_id VARCHAR(32) NOT NULL,
    owner_user_id VARCHAR(64) NOT NULL,
    borrower_user_id VARCHAR(64) NOT NULL,
    deck_name VARCHAR(120) NOT NULL,
    deck_cards JSONB NOT NULL DEFAULT '[]'::jsonb,
    allowed_contexts JSONB NOT NULL DEFAULT '["friendly", "private_room", "casual_ai"]'::jsonb,
    duration_hours INTEGER NOT NULL CHECK (duration_hours BETWEEN 1 AND 168),
    status VARCHAR(24) NOT NULL CHECK (status IN ('active', 'returned', 'revoked', 'expired')),
    loaned_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL,
    ended_at TIMESTAMPTZ,
    CONSTRAINT chk_p2p_loans_distinct_users CHECK (owner_user_id <> borrower_user_id)
);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'chk_p2p_deck_loans_tcg_id'
    ) THEN
        ALTER TABLE p2p_deck_loans
            ADD CONSTRAINT chk_p2p_deck_loans_tcg_id
            CHECK (tcg_id IN ('duel_monsters', 'pokemon', 'magic', 'generic'));
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_p2p_loans_borrower_status
    ON p2p_deck_loans(borrower_user_id, status, expires_at);

CREATE INDEX IF NOT EXISTS idx_p2p_loans_owner_status
    ON p2p_deck_loans(owner_user_id, status);