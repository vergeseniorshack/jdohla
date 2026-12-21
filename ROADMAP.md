# Card TCG IA — Roadmap

This roadmap tracks the evolution of **Card TCG IA** from a modular multi-TCG engine and containerized backend into a full-featured tactical AI assistant and interactive web platform.

## Completed Milestones (`0.1.0-alpha.1` & `0.2.0-alpha.1`)

- **Core Multi-TCG Engine & CLI (`v0.8.0-alpha` – `0.1.0-alpha.1`):**
  - TCG-agnostic `GameEngine`, `EventBus`, Pydantic state models, `chains.py`, `fog_of_war.py`, and unified CLI (`src/card_tcg_ia/main.py`).
  - **Duel Monsters (`DuelMonsterPlugin`):** Zones, phases, Normal/Tribute/Extra Deck summons, Spell Speed & LIFO chains, card effects, tokens, and Egyptian God mechanics.
  - **Pokémon TCG (`PokemonTCGPlugin`):** Zones, phases, opening/prizes/mulligan, energy/retreat/evolution, Trainer subtypes, Abilities, Rule Box Pokémon, all 5 Special Conditions, format validation, and `.cache/pokemon/` sync.
  - **Magic: The Gathering (`MagicPlugin`):** Scryfall catalog client with cache and `sync_latest`, format/deck validation (Constructed, Limited, Commander), zones, phases, mana pool, stack/priority, and combat resolution.
  - **Catalogs & Player/Tournament Hub:** YGOPRODeck, Scryfall, and Pokémon catalog clients, deck import (*Master Duel*, *Pokémon TCG Live*), match stats, and tournament management.
- **Containerized Stack & FastAPI Layer (`0.2.0-alpha.1`):**
  - Multi-stage Python 3.13 `Dockerfile` and `docker-compose.yml` (`api`, `db` on PostgreSQL 17, `redis` on Redis 7, on-demand `cli`, and reserved `frontend` container on `:3000`).
  - FastAPI REST service (`/health`, `/docs`, `/api/v1/duels`, `/api/v1/ai/*`, `/api/v1/auth/*`, `/api/v1/social/*`, `/api/v1/worlds/*`, and per-TCG routers).
- **Tactical AI Copilot, Multi-Agent Gateway & Telemetry (`0.2.0-alpha.1`):**
  - Provider-agnostic LLM gateway (`gemini` free-tier default + heuristic fallback, `groq`, `openai`/ChatGPT, `anthropic`/Claude, `deepseek`, `xai`/Grok, `mistral`, `ollama`).
  - External agent connectors (`perplexity`, `devin`, `openai_agent`) and **Model Context Protocol (MCP)** bridge (`POST /api/v1/ai/mcp`) for **Claude Code** and **Claude Cowork**.
  - 3-layer memory (`ai_player_profiles`, `ai_opponent_scouting`, `ai_tournament_insights` + Redis board-hash cache), token budget estimation (`min` vs. `recommended`), `ai_telemetry` tracking, and 3D orb visual state contracts (`OrbVisualState`).
- **Full Database & Redis Persistence, SQL Hardening & Symmetric Architecture (`0.2.0-alpha.1`):**
  - Replaced in-memory-only duel storage with durable **Redis 7** + **PostgreSQL 17** rehydratable sessions (`src/card_tcg_ia/api/session_store.py`).
  - Implemented ordered, idempotent PostgreSQL 17 migrations (`01-init.sql` through `06-hardening.sql`) mounted in `docker-compose.yml`, adding auth/profiles, social/wishlists, multi-TCG world integration, catalog sync pipelines, `CHECK` constraints on `tcg_id`, unique indexes, and settlement traceability (`ruleset_version`, `format_id`, `session_game_id`).
  - Added deck legality validation (`legality_guard.py`) and idempotent match settlement (`PostgresWorldRepository.record_settlement_idempotent`) with dedicated regression coverage (`tests/api/test_backend_hardening_regression.py`).
  - Reorganized the repository symmetrically by TCG across `plugins/duel_monsters/`, `progression/{ygo,pokemon,magic}/`, `api/routers/{ygo,pokemon,magic}/`, and `tests/{ygo,pokemon,magic,ai,api,core}/`, verified with **103+ passing `pytest` tests** inside Docker.

## Upcoming Phases

### Phase 1: Web Frontend (`React` + `TypeScript` + `Vite` + `Tailwind`)
- Initialize the `frontend` container (`:3000`) connected to FastAPI (`:8000`) via `VITE_API_BASE_URL`.
- Build the **TCG Lobby & World Router**, **Interactive Duel Arena** (zones, phases, narration log, and tactical AI panel), **Catalog Explorer**, and **Player & Tournament Hub**.

### Phase 2: Animated 3D Siri-Style Tactical Orb
- Integrate an animated 3D orb component in the Web Frontend driven directly by `orb_state` (`idle`, `thinking`, `tactical_suggestion`, `danger_alert`, `opponent_pattern_detected`, `victory_analysis`) and live token/coaching events.

### Phase 3: Real-Time PvP & Production Hardening
- Add WebSockets for live PvP duel rooms, turn synchronization, and matchmaking updates.
- Expand GitHub Actions CI/CD to include clean PostgreSQL 17 migration checks alongside the full `pytest` suite.

### Phase 4: Additional TCG Plugins & Competitive Analytics
- Expand plugin support to additional TCGs on top of `TCGPlugin` and enrich tournament matchup analytics and deck-tuning recommendations.


---

[📡 free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
