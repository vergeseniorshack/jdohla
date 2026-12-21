> 📊 **free trading signals — daily picks** · [daily picks](https://194-242-56-10.sslip.io/m/gh)

![Card TCG IA Banner](assets/banner.jpg)

# Card TCG IA — Multi-TCG AI & Duel Engine

**Card TCG IA** is a modular, containerized **Python** engine, REST API, and tactical AI assistant for Trading Card Games (TCGs). It is built around a symmetric multi-TCG plugin architecture and includes an event bus, anime-style narration, external catalog integration and synchronization, per-TCG progression/economy/matchmaking worlds, authentication and social systems, a unified player/tournament hub, a provider-agnostic LLM gateway, external agent and **Model Context Protocol (MCP)** connectors, persistent player/opponent/tournament memory, token telemetry, **FastAPI** HTTP services, **PostgreSQL 17** (with idempotent migrations `001`–`006`), **Redis 7** infrastructure via **Docker Compose**, an interactive CLI entry point, and automated tests with `pytest`.

### Version, Number & Stage

- **Current version:** `0.2.0-alpha.1`
- **Build / milestone number:** Multi-TCG Backend Hardening, Symmetric Architecture & Adaptive AI Copilot (`0.2.0-alpha.1`)
- **Project stage:** **Alpha — Active Development (Backend Hardened, Frontend Ready)**. The core engine, **Yu-Gi-Oh! (Duel Monsters)**, **Pokémon TCG**, and **Magic: The Gathering** backend modules, progression/economy/matchmaking worlds, auth and social layers, catalog synchronization clients, **FastAPI** REST layer (`src/card_tcg_ia/api/app.py` and modular `api/routers/`), tactical AI copilot (`src/card_tcg_ia/ai/`), **PostgreSQL 17** schema and migrations (`docker/postgres/init.sql` + `migrations/002`–`006`), **Redis 7** state/cache service, multi-stage Docker runtime, and unified CLI entry point (`src/card_tcg_ia/main.py`) are operational and verified with **103+ passing `pytest` tests** both locally and inside Docker.

### Version History

- **`0.2.0-alpha.1` (Current):**
  - **Backend Hardening & SQL Integrity (`006_integrity_hardening.sql`):** Added `CHECK` constraints that validate `tcg_id` across 8 progression, deck, box, collection, and duel room tables. Added unique indexes for trade wishlists, unordered friendship pairs, and catalog sets. Added traceability columns (`ruleset_version`, `format_id`, `session_game_id`) on `tcg_world_settlements`. Mounted `01-init.sql` through `06-hardening.sql` in `docker-compose.yml` for clean PostgreSQL 17 startups.
  - **Deck Legality & Idempotent Settlement:** Added `legality_guard.py`, which blocks `banned`, `rotated`, and over-limit card copies, along with `PostgresWorldRepository.record_settlement_idempotent`. These changes are covered by dedicated regression tests (`tests/api/test_backend_hardening_regression.py`).
  - **Symmetric Multi-TCG Reorganization:** Grouped `progression/` into `ygo/`, `pokemon/`, and `magic/` subpackages and grouped TCG FastAPI routers into `api/routers/{ygo,pokemon,magic}/`. Unified `plugins/duel_monsters/` with `ygoprodeck_client.py`, `ygo_catalog.py`, `ygo_hub_cli.py`, and `ygo_search_cli.py`. Organized `tests/` into `ygo/`, `pokemon/`, `magic/`, `ai/`, `api/`, and `core/`, and moved `pytest.ini` to the repository root.
  - **Tactical AI Copilot, Multi-Agent Gateway & Docker Orchestration:** Added `ai/` (`models.py`, `providers.py`, `agents.py`, `memory.py`, `tcg_prompts.py`, `tcg_ruleset_context.py`, `assist_context.py`, `copilot.py`) and `api/ai_router.py` supporting free-tier defaults (`Gemini` with heuristic fallback, plus `Groq`) and configurable connectors for **OpenAI (ChatGPT)**, **Anthropic (Claude)**, **DeepSeek**, **xAI (Grok)**, **Mistral**, **Ollama**, **Perplexity**, **Devin AI**, and **Claude Code / Claude Cowork (MCP)**; added 3-layer memory, token telemetry, and 3D orb visual states (`OrbVisualState`); expanded the test suite to **103+ passing `pytest` tests**.
- **`0.1.0-alpha.1` (Previous):** Completed and hardened the multi-TCG backend across **Magic: The Gathering**, **Yu-Gi-Oh! (Duel Monsters)**, and **Pokémon TCG**; added `ScryfallCatalogClient` (`plugins/magic/scryfall_client.py`) and `YGOProDeckClient` with local cache and `sync_latest` set/card synchronization, plus `sync_latest` in `PokemonCatalogClient`; resolved `required_tributes` god-key matching, `summon_ritual` index removal, `normal_summoned_turn` persistence in `PlayerState.resources`, `ChainResolver` *Spell Speed* and *LIFO* integration, and `main.py` cleanup with `evaluate_plugin_victory` and `step_plugin_turn`; expanded the test suite to **46 passing `pytest` tests**.
- **`v0.9.0-alpha` (Earlier):** Full implementation of the **Pokémon TCG** backend (`PokemonTCGPlugin`, *Item*, *Supporter*, *Stadium*, and *Tool* Trainers, Abilities, multi-prize *Rule Box* Pokémon, all 5 Special Conditions, catalog/set client with `.cache/pokemon/` cache, format rules, and 60-card deck validator), integration with `AnimeNarrator`, `HeuristicStrategist`, and `PlayerHubService` (*Pokémon TCG Live* import and multi-TCG stats), and test suite expanded to **23 passing `pytest` tests**.
- **`v0.8.0-alpha` (Initial Alpha):** Completion of core *Duel Monsters* (`DuelMonsterPlugin`, zones, phases, summons, tokens, Egyptian Gods, LIFO chain, card effects, and advanced mechanics), YGOPRODeck catalog/search with version checks (`.cache/ygo/`), and unified player/tournament hub verified with **12 passing `pytest` tests**.

### Project Status

- **Containerized Infrastructure (`Dockerfile`, `docker-compose.yml`, `docker/postgres/`):** Multi-stage Python 3.13 image running as a non-root user (`appuser`), orchestrated alongside **PostgreSQL 17** (`postgres:17-alpine` on port `5432` with `01-init.sql` through `06-hardening.sql` mounted), **Redis 7** (`redis:7-alpine` on port `6379`), **FastAPI / Uvicorn** (`api` on port `8000`), an on-demand interactive `cli` container (`tools` profile), and a reserved `frontend` container (`frontend` profile on port `3000`).
- **FastAPI REST Layer & Modular Routers (`src/card_tcg_ia/api/`):** Centralized environment settings (`AppSettings`), rehydratable duel sessions (`session_store.py`), global routers (`ai_router.py`, `auth_router.py`, `social_router.py`, `worlds_router.py`), and symmetric TCG routers under `api/routers/{ygo,pokemon,magic}/` covering progression, economy, and matchmaking, plus live PostgreSQL/Redis health checks (`GET /health`) and Swagger UI (`/docs`).
- **Multi-TCG Progression, Auth & Social (`progression/`, `auth/`, `social/`, `notifications/`):** Independent progression, economy, deck building, assessment/achievements, and matchmaking services per TCG under `progression/{ygo,pokemon,magic}/`, unified via `multi_tcg_hub.py`, `legality_guard.py`, and `postgres_world_repository.py`, alongside JWT/security auth, friendships, universal search, wishlists, and email notifications.
- **Multi-Provider LLM Gateway & Agent Connectors (`src/card_tcg_ia/ai/`):** Adapter gateway supporting `heuristic_local` fallback (`$0`), `gemini` (free-tier default), `groq`, `openai` (ChatGPT), `anthropic` (Claude), `deepseek`, `xai` (Grok), `mistral`, and `ollama`, plus external connectors for `perplexity`, `devin`, `openai_agent`, and `MCPAgentBridge` for **Claude Code** and **Claude Cowork**.
- **Adaptive Memory & Token Telemetry (`ai/memory.py`, `ai/tcg_prompts.py`, `ai/copilot.py`):** Compact TCG-specific board digests (hiding private opponent hand info), Redis state-hash caching, persistent PostgreSQL learning profiles (`ai_player_profiles`, `ai_opponent_scouting`, `ai_tournament_insights`), token usage accounting, and 3D orb state signaling (`OrbVisualState`).
- **Unified CLI Entry Point (`src/card_tcg_ia/main.py`):** Single package entry point handling `--tcg` arguments, interactive TCG selection (`_select_tcg_context`), game state setup (`_create_tcg_state`), `evaluate_plugin_victory` and `step_plugin_turn` helpers, duel simulation, and the interactive post-duel action loop (`1`–`4`).
- **Core Engine (`core/`):** TCG-agnostic game loop, turns, phases, chains (`chains.py`), fog of war (`fog_of_war.py`), resources/life points, game-over handling, and event dispatching (`EventBus`).
- **Duel Monsters Plugin (`plugins/duel_monsters/`):** Duel zones, phases, Normal/Tribute/Ritual/Fusion/Synchro/Xyz/Pendulum/Link summons, Spell/Trap `SET` and *Spell Speed* rules, `Token` handling, **Egyptian God** mechanics, and integrated YGOPRODeck client, catalog, and CLI tools (`ygoprodeck_client.py`, `ygo_catalog.py`, `ygo_hub_cli.py`, `ygo_search_cli.py`).
- **Pokémon TCG Plugin (`plugins/pokemon/`):** Zones, phases, opening setup with *mulligan* and prizes, energy limit, evolution, retreat, Trainer cards, Abilities, multi-prize *Rule Box* Pokémon, all 5 Special Conditions, catalog/set client with `.cache/pokemon/` cache and synchronization, and deck validation (`standard`, `expanded`, `unlimited`, `glc`).
- **Magic: The Gathering Plugin (`plugins/magic/`):** Scryfall catalog client (`scryfall_client.py`) with cache and `sync_latest`, deck and format validation (`rules_and_decks.py` for Constructed, Limited, and Commander), zones, turn phases, mana pool, stack/priority resolution, and combat resolution.
- **LIFO Chain, Card Effects & Advanced Mechanics (`plugins/chain_engine.py`, `card_effects.py`, `advanced_mechanics.py`):** Shared reverse chain resolution (*LIFO*), card effect registry, Pendulum scales, Xyz material detaching, battle position changes, and phase/battle triggers.
- **Catalog Sync Pipeline & Redis Cache (`catalogs/`):** Automated catalog snapshot sync (`sync_pipeline.py`) and Redis cache invalidation (`redis_cache.py`).
- **Automated Tests & CI (`pytest`, `.github/workflows/tests.yml`):** 103+ unit, integration, and hardening regression tests organized under `tests/{ygo,pokemon,magic,ai,api,core}/`, passing locally and inside Docker (`docker compose exec api pytest -q`).
- **License & Intellectual Property (`LICENSE`):** Public open-source repository on GitHub welcoming community contributions while retaining intellectual property rights with Douglas López Fernández and prohibiting unauthorized commercial use, sale, or monetization without prior written permission.

### Container Services & Default Ports

| Service | Container Name | Image / Stack | Default Port | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| **`api`** | `card_tcg_api` | Python 3.13 + FastAPI + Uvicorn | `8000` | Multi-TCG REST API, Swagger UI (`/docs`), AI copilot/MCP endpoints, and catalog sync |
| **`db`** | `card_tcg_db` | `postgres:17-alpine` | `5432` | Relational persistence (`01-init.sql` through `06-hardening.sql`) |
| **`redis`** | `card_tcg_redis` | `redis:7-alpine` | `6379` | Live session state, AI board-hash caching, and catalog cache |
| **`cli`** | `card_tcg_cli` | Python 3.13 (`tools` profile) | — | Interactive terminal selector and duel CLI inside Docker |
| **`frontend`** | `card_tcg_frontend` | `node:22-alpine` (`frontend` profile) | `3000` | Reserved web UI container wired to `api` over `tcg_network` |

### Requirements

- **Dockerized workflow (Recommended):** **Docker Desktop** (or Docker Engine + **Docker Compose v2**).
- **Local Python workflow:** `Python 3.11+` (tested and containerized on `Python 3.13` inside `.venv` and `python:3.13-slim`).
- **Core dependencies (`pyproject.toml`):** `pydantic`, `rich`, `fastapi`, `uvicorn[standard]`, `psycopg[binary]`, `redis`, `httpx`, and `pytest` (`dev`).
- **Version control:** `Git` for tracking commits and pushing to the repository.
- **Network & local cache:** Internet access to query external catalogs, LLMs, or external agents, plus disk space for Docker volumes (`postgres_data`, `redis_data`, `catalog_cache`) or local `.cache/` directories.

### Operating System Compatibility

- **Windows:** **Supported and verified** (active development environment on Windows with **Docker Desktop**, `Python 3.13.1`, `pytest`, and PowerShell).
- **Linux:** **Supported** (native Docker Engine / Compose support; Python engine, FastAPI service, `pytest`, and HTTP catalog/AI clients run on standard Linux distributions; CLI artwork opening uses `xdg-open`).
- **macOS:** **Supported** (runs via Docker Desktop or local virtual environment; CLI artwork opening uses `open`).

### Legal

Card TCG IA is an independent project, not affiliated with, sponsored by, or endorsed by Wizards of the Coast, Konami, The Pokémon Company, Nintendo, Game Freak, Creatures, Scryfall, or YGOPRODeck.

- **All game names, franchises, card names, decks, mechanics, characters, and trademarks are the property of their respective owners.**
- **This repository does not bundle proprietary Wizards of the Coast, Konami, or The Pokémon Company databases or automate access to private game accounts.**
- **Card catalog data and artwork URLs retrieved by the catalog clients come from public sources such as the YGOPRODeck API, Pokémon TCG API, and Scryfall, subject to their own terms and rate limits.**

### Copyright

- **Copyright (c) 2026 the Card TCG IA authors (as recorded per commit author in the Git history).**
- **Original code written for the engine, API, AI copilot, Docker orchestration, plugins, narrator, strategist, catalogs, hub, and test suite belongs to its respective authors in the repository.**
- **Card artwork, official designs, third-party trademarks, and catalog data remain subject to the copyrights and terms of their respective owners or providers.**

### License

- **Project source code, architecture, prompts, and documentation are publicly available on GitHub for non-commercial, personal, educational, and collaborative open-source use under the modified MIT terms in the `LICENSE` file at the repository root.**
- **Commercial use, sale, sublicensing, paid SaaS/hosting, or monetization of the Software—in whole or in part—is prohibited without prior, express, and written authorization from Douglas López Fernández.**
- **Contributions submitted to the repository are accepted under the terms of `LICENSE` while preserving original intellectual property rights and third-party rights over external trademarks, logos, and card artwork.**

### Key Layout

```text
card-tcg-ia/
├── .dockerignore                 # Build exclusions for lean, secure Docker images
├── .env.example                  # Environment template (ports, Postgres, Redis, LLMs, agents)
├── Dockerfile                    # Multi-stage Python 3.13 build (builder + non-root runtime)
├── docker-compose.yml            # Multi-container orchestration (db, redis, api, cli, frontend)
├── pyproject.toml                # Package metadata and dependencies
├── pytest.ini                    # Pytest configuration at repository root
├── docker/
│   └── postgres/
│       ├── init.sql              # Base PostgreSQL 17 schema (core tables + AI memory/telemetry)
│       └── migrations/           # Ordered idempotent migrations (002–006)
│           ├── 002_auth_and_profiles.sql
│           ├── 003_social_and_tcg_progression.sql
│           ├── 004_multi_tcg_world_integration.sql
│           ├── 005_catalog_sync_and_idempotent_settlement.sql
│           └── 006_integrity_hardening.sql
├── docs/
│   └── Card TCG IA — Technical Backend Specification.pdf
├── frontend/
│   └── Dockerfile.dev            # Development container scaffold for the upcoming Web UI (:3000)
├── scripts/
│   └── generate_tech_spec_pdf.py # Technical specification PDF generator
├── src/card_tcg_ia/
│   ├── __init__.py               # Package metadata and __version__
│   ├── config.py                 # Centralized environment settings (AppSettings)
│   ├── main.py                   # Unified CLI entry point, selector, helpers, and action menu
│   ├── ai/                       # Copilot, narrator, strategist, providers, agents, memory & prompts
│   ├── api/
│   │   ├── app.py                # FastAPI server (health, duels, CORS, catalog sync, routers)
│   │   ├── session_store.py      # Rehydratable Redis/PostgreSQL duel session store
│   │   ├── ai_router.py          # AI assist, token budget, telemetry, learning, agents & MCP
│   │   ├── auth_router.py        # Authentication and profile endpoints
│   │   ├── social_router.py      # Friendships, universal search, and wishlist endpoints
│   │   ├── worlds_router.py      # Unified Multi-TCG World Router
│   │   └── routers/
│   │       ├── ygo/              # Yu-Gi-Oh! economy, matchmaking, and progression routers
│   │       ├── pokemon/          # Pokémon TCG economy, matchmaking, and progression routers
│   │       └── magic/            # Magic: The Gathering economy, matchmaking, and progression routers
│   ├── auth/                     # Auth models, security helpers, and store
│   ├── catalogs/                 # AutoCatalogSyncPipeline and Redis cache invalidation
│   ├── core/                     # Engine, chains, events, fog_of_war, models, and TCG selector
│   ├── notifications/            # Email notification service (mailer.py)
│   ├── plugins/
│   │   ├── base.py               # TCGPlugin base interface + shared mechanics/hub
│   │   ├── duel_monsters/        # Duel Monsters plugin, YGOPRODeck client, catalog & CLI tools
│   │   ├── pokemon/              # Pokémon TCG plugin, trainers/conditions, and catalog
│   │   ├── magic/                # Magic: The Gathering plugin, deck rules, and Scryfall client
│   │   └── generic/              # Generic reference plugin
│   ├── progression/
│   │   ├── legality_guard.py     # Deck legality validation (banned/rotated/copy limits)
│   │   ├── multi_tcg_hub.py      # Unified Multi-TCG progression hub
│   │   ├── postgres_world_repository.py  # Idempotent settlement & sync persistence
│   │   ├── ygo/                  # Yu-Gi-Oh! models, assessment, economy, matchmaking, service
│   │   ├── pokemon/              # Pokémon TCG models, assessment, economy, matchmaking, service
│   │   └── magic/                # Magic models, assessment, economy, matchmaking, service
│   ├── social/                   # Social models and service
│   └── ui/
│       └── cli.py                # DuelCLI interactive selector, state summary, and narration
└── tests/                        # Suite of 103+ pytest tests grouped by domain
    ├── ygo/                      # Yu-Gi-Oh! tests
    ├── pokemon/                  # Pokémon TCG tests
    ├── magic/                    # Magic: The Gathering tests
    ├── ai/                       # Copilot, memory, providers, and guardrails tests
    ├── api/                      # API, auth, social, worlds, and hardening regression tests
    └── core/                     # Core engine, chains, fog of war, events, and plugins tests
```

### Quick Start with Docker (Recommended)

- **1. Create your local .env file from the template.**
```text
# PowerShell (Windows)
Copy-Item .env.example .env
```

```text
# Linux / macOS
cp .env.example .env
```

- **2. Build and start PostgreSQL, Redis, and the FastAPI Backend.**
```text
docker compose up -d --build
```

- **3. Verify API, PostgreSQL, and Redis health.**
```text
Health endpoint: http://localhost:8000/health
Interactive Swagger UI: http://localhost:8000/docs
AI Token Budget endpoint: http://localhost:8000/api/v1/ai/token-budget
```

```text
# PowerShell health & AI token budget checks
Invoke-RestMethod http://localhost:8000/health | ConvertTo-Json -Depth 4
Invoke-RestMethod "http://localhost:8000/api/v1/ai/token-budget?mode=tactical_hint&expected_turns_per_duel=8&rounds_in_tournament=4" | ConvertTo-Json -Depth 5
```

- **4. Run the 103+ pytest tests inside the running API container.**
```text
docker compose exec api pytest -q
```

- **5. Launch the interactive CLI inside Docker (on-demand tools profile.).**
```text
docker compose --profile tools run --rm cli
```

- **6. Stop containers (preserving database and catalog cache volumes.).**
```text
docker compose down
```

## Local Python Execution (Virtual Environment.)

- **Install dependencies in editable mode.**
```text
pip install -e ".[dev]"
```

- **Run the FastAPI server locall.y**
```text
uvicorn card_tcg_ia.api.app:app --reload --host 0.0.0.0 --port 8000
```

- **Launch the Unified CLI Entry Point.**
```text
python src/card_tcg_ia/main.py
```

- **Or pass --tcg directly (duel_monsters, pokemon, magic, or generic).**
```text
python src/card_tcg_ia/main.py --tcg magic
```

- **Run Test Suite Locally.**
```text
pytest -q
```

- **Search Cards in the Catalog and Open Artwork.**
```text
python -m card_tcg_ia.plugins.ygo_search_cli --fname "Blue-Eyes" --limit 2 --open-art
```

- **Launch the Unified Player, Deck, Catalog, and Tournament CLI View.**
```text
python -m card_tcg_ia.plugins.ygo_hub_cli
```


---

### 📡 Follow

free trading signals — daily picks → https://194-242-56-10.sslip.io/m/gh
