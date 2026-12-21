-- 012_virtual_currencies_and_store.sql
-- Multi-TCG Currencies, Tamper-Evident HMAC Ledger, Localized Stripe Gem Checkout & Virtual Store

CREATE TABLE IF NOT EXISTS user_currency_wallets (
    user_id VARCHAR(64) NOT NULL,
    currency_code VARCHAR(24) NOT NULL CHECK (
        currency_code IN ('NEXUS_GEMS', 'KAIBA_CREDITS', 'POKE_TOKENS', 'AETHER_GOLD')
    ),
    balance BIGINT NOT NULL DEFAULT 0 CHECK (balance >= 0),
    paid_balance BIGINT NOT NULL DEFAULT 0 CHECK (paid_balance >= 0),
    bonus_balance BIGINT NOT NULL DEFAULT 0 CHECK (bonus_balance >= 0),
    last_entry_hmac VARCHAR(64) NOT NULL DEFAULT 'GENESIS',
    is_frozen BOOLEAN NOT NULL DEFAULT FALSE,
    trade_restricted BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, currency_code),
    CONSTRAINT chk_wallet_subbalances CHECK (paid_balance + bonus_balance = balance)
);

CREATE TABLE IF NOT EXISTS economy_ledger_entries (
    entry_id VARCHAR(64) PRIMARY KEY,
    user_id VARCHAR(64) NOT NULL,
    currency_code VARCHAR(24) NOT NULL CHECK (
        currency_code IN ('NEXUS_GEMS', 'KAIBA_CREDITS', 'POKE_TOKENS', 'AETHER_GOLD')
    ),
    counterparty_account VARCHAR(64) NOT NULL,
    tx_type VARCHAR(32) NOT NULL CHECK (
        tx_type IN (
            'quest_reward',
            'level_up_reward',
            'fiat_gem_purchase',
            'fiat_refund_clawback',
            'store_purchase',
            'gem_to_soft_exchange',
            'admin_adjustment'
        )
    ),
    delta_amount BIGINT NOT NULL CHECK (delta_amount <> 0),
    paid_delta BIGINT NOT NULL DEFAULT 0,
    bonus_delta BIGINT NOT NULL DEFAULT 0,
    balance_after BIGINT NOT NULL CHECK (balance_after >= 0),
    reference_id VARCHAR(160) NOT NULL UNIQUE,
    description VARCHAR(240) NOT NULL DEFAULT '',
    prev_entry_hmac VARCHAR(64) NOT NULL,
    entry_hmac VARCHAR(64) NOT NULL,
    created_at VARCHAR(40) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_economy_ledger_user_curr
    ON economy_ledger_entries(user_id, currency_code, created_at);

CREATE TABLE IF NOT EXISTS fiat_gem_orders (
    order_id VARCHAR(64) PRIMARY KEY,
    user_id VARCHAR(64) NOT NULL,
    package_sku VARCHAR(64) NOT NULL,
    base_gems INTEGER NOT NULL CHECK (base_gems > 0),
    bonus_gems INTEGER NOT NULL DEFAULT 0 CHECK (bonus_gems >= 0),
    country_code VARCHAR(8) NOT NULL DEFAULT 'US',
    fiat_currency VARCHAR(8) NOT NULL,
    localized_amount_minor BIGINT NOT NULL CHECK (localized_amount_minor > 0),
    localized_display_price VARCHAR(48) NOT NULL,
    usd_base_cents INTEGER NOT NULL CHECK (usd_base_cents > 0),
    provider VARCHAR(24) NOT NULL DEFAULT 'stripe',
    provider_session_id VARCHAR(128) NOT NULL UNIQUE,
    status VARCHAR(24) NOT NULL CHECK (
        status IN ('pending_payment', 'fulfilled', 'refunded', 'disputed', 'expired')
    ),
    encrypted_receipt_payload TEXT,
    key_version VARCHAR(16) NOT NULL DEFAULT 'v1',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    fulfilled_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_fiat_gem_orders_user
    ON fiat_gem_orders(user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS processed_payment_webhooks (
    provider_event_id VARCHAR(128) PRIMARY KEY,
    order_id VARCHAR(64) NOT NULL,
    event_type VARCHAR(64) NOT NULL,
    signature_timestamp BIGINT NOT NULL,
    processed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS virtual_store_items (
    item_sku VARCHAR(80) PRIMARY KEY,
    tcg_id VARCHAR(32) NOT NULL CHECK (
        tcg_id IN ('duel_monsters', 'pokemon', 'magic', 'global')
    ),
    category VARCHAR(40) NOT NULL,
    name VARCHAR(140) NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    soft_currency_code VARCHAR(24),
    soft_price BIGINT CHECK (soft_price IS NULL OR soft_price > 0),
    gem_price BIGINT CHECK (gem_price IS NULL OR gem_price > 0),
    max_per_user INTEGER NOT NULL DEFAULT 1 CHECK (max_per_user >= 1),
    grant_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS user_owned_store_items (
    user_id VARCHAR(64) NOT NULL,
    item_sku VARCHAR(80) NOT NULL,
    tcg_id VARCHAR(32) NOT NULL,
    category VARCHAR(40) NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 1 CHECK (quantity >= 1),
    is_equipped BOOLEAN NOT NULL DEFAULT FALSE,
    last_ledger_entry_id VARCHAR(64) NOT NULL,
    acquired_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, item_sku)
);

CREATE INDEX IF NOT EXISTS idx_user_owned_items_equipped
    ON user_owned_store_items(user_id, tcg_id, category, is_equipped);