---

### 2. `CHANGELOG.md`

```markdown
# Changelog

All notable changes to **Card TCG IA** are documented in this file following [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Semantic Versioning](https://semver.org/).

## [0.2.0-alpha.1] - 2026-12-18

### Added
* **SQL Integrity Hardening (`006_integrity_hardening.sql`):**
  * `CHECK` constraints validating `tcg_id` across 8 progression, deck, box, collection, and duel room tables.
  * Unique indexes for trade wishlists, unordered friendship pairs, and catalog sets.
  * Traceability columns (`ruleset_version`, `format_id`, `session_game_id`) and a dedicated index on `tcg_world_settlements`.
* **Deck Legality & Idempotent Settlement:**
  * Legality guard (`legality_guard.py`) blocking `banned`, `rotated`, or over-limit card copies.
  * Idempotent match settlement recording in `PostgresWorldRepository` (`record_settlement_idempotent`).
* **Regression Tests (`tests/api/test_backend_hardening_regression.py`):** Dedicated coverage for `validate_deck_legality` and idempotent `settle_match` replay.
* **Ordered Docker Migration Mounting:** `docker-compose.yml` now mounts `01-init.sql` through `06-hardening.sql` into `/docker-entrypoint-initdb.d/` for clean installs.

### Changed
* **Symmetric TCG Repository Reorganization (Phases 1–3):**
  * `tests/` grouped into `ygo/`, `pokemon/`, `magic/`, `ai/`, `api/`, and `core/`.
  * `src/card_tcg_ia/progression/` split into `ygo/`, `pokemon/`, and `magic/` subpackages while keeping shared modules at root.
  * `src/card_tcg_ia/api/routers/` introduced to group the 9 TCG-specific routers.
  * `src/card_tcg_ia/plugins/duel_monsters/` unified with `ygo_catalog.py`, `ygoprodeck_client.py`, `ygo_hub_cli.py`, and `ygo_search_cli.py`.
* Moved `pytest.ini` to the repository root.

### Removed
* Empty duplicate Markdown files in `docs/` (`docs/ARCHITECTURE.md` and `docs/ROADMAP.md`) and `.zip` backup archives from the repository root.


---

📡 Signals: [free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
