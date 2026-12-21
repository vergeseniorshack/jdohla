# Security Policy

## Supported Versions

Currently supported releases for security updates and fixes:

| Version | Supported | Notes |
| :--- | :--- | :--- |
| `0.2.0-alpha.1` | Yes | Active Docker Compose (`api`, `db`, `redis`, `cli`, `frontend`), hardened PostgreSQL 17 migrations (`001`–`006`), modular Multi-TCG FastAPI REST/MCP, and Multi-AI Copilot release |
| `0.1.0-alpha.1` | Security fixes only | Previous multi-TCG engine, catalog sync, and CLI release |
| `< 0.1.0` | No | Early alpha prototypes no longer maintained |

## Scope of Security Considerations

When reviewing or hardening **Card TCG IA**, pay particular attention to:

- **API Keys, Auth Secrets & Credentials:** Provider and agent credentials (`GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `DEEPSEEK_API_KEY`, `XAI_API_KEY`, `MISTRAL_API_KEY`, `PERPLEXITY_API_KEY`, `DEVIN_API_KEY`, `POKEMON_TCG_API_KEY`, `MCP_BRIDGE_TOKEN`), authentication/signing secrets (`src/card_tcg_ia/auth/security.py`), SMTP/mailer credentials (`src/card_tcg_ia/notifications/mailer.py`), and PostgreSQL/Redis credentials (`POSTGRES_PASSWORD`, `DATABASE_URL`, `REDIS_URL`).
- **FastAPI REST, Auth, World & MCP Endpoints:** Authentication and profile routes (`auth_router.py`), social/friendship/wishlist routes (`social_router.py`), unified world routes (`worlds_router.py`), per-TCG economy/matchmaking/progression routers (`src/card_tcg_ia/api/routers/{ygo,pokemon,magic}/`), duel session management (`/api/v1/duels`), catalog sync (`/api/v1/catalogs/{tcg_id}/sync`), tactical AI assistance (`/api/v1/duels/{game_id}/ai/assist`), learning and telemetry endpoints (`/api/v1/ai/*`), external agent connectors (`/api/v1/ai/agents/*`), and the JSON-RPC 2.0 Model Context Protocol endpoint (`/api/v1/ai/mcp`).
- **Data Stores, Integrity & Cache Volumes:** PostgreSQL 17 schema and idempotent migrations `001`–`006` (`docker/postgres/init.sql` and `docker/postgres/migrations/002`–`006`, including `tcg_id` `CHECK` constraints, unique indexes, and idempotent `tcg_world_settlements`), deck legality validation (`src/card_tcg_ia/progression/legality_guard.py`), rehydratable Redis 7 / PostgreSQL 17 duel sessions (`src/card_tcg_ia/api/session_store.py`), and local `.cache/` catalog directories.
- **Container & Runtime Configuration:** Multi-stage non-root `Dockerfile`, `docker-compose.yml` port mappings (`8000`, `5432`, `6379`, `3000`), read-only SQL migration mounts (`/docker-entrypoint-initdb.d/`), and CORS settings.

## Reporting a Vulnerability

Please **do not** report security vulnerabilities through public GitHub issues if doing so could expose sensitive details, credentials, or exploit steps.

Instead, report vulnerabilities privately to the repository maintainers via GitHub's private vulnerability reporting / security advisory feature on `RootDouglas10/card-tcg-ia` (or by contacting the primary maintainer recorded in the Git commit history). Include:

- A clear description of the vulnerability and affected files or endpoints.
- Step-by-step reproduction details or a minimal proof of concept.
- Potential impact and suggested remediation, if known.

We will review reports promptly and coordinate remediation before public disclosure.

## Security Best Practices

- **Never commit `.env`, secrets, or archive backups:** Keep `.env`, API keys, bearer tokens, database passwords, and `.zip` repository snapshots out of Git and container images.
- **Rotate exposed keys immediately:** If an API key, MCP token, auth secret, or database credential is accidentally committed or printed in logs, revoke and rotate it right away.
- **Scope network and CORS access appropriately:** Default `docker-compose.yml` ports are configured for local development; bind database and Redis ports to internal networks or `127.0.0.1` and restrict CORS `allow_origins` before deploying outside a trusted local environment.
- **Preserve SQL and legality guardrails:** Keep `006_integrity_hardening.sql` constraints active in PostgreSQL 17 and do not bypass `legality_guard.py` or `record_settlement_idempotent` on progression/matchmaking write paths.
- **Enforce token and rate guardrails:** Keep `AI_FALLBACK_TO_HEURISTIC`, output token caps (`AI_MAX_OUTPUT_TOKENS`), cooldowns (`AI_COOLDOWN_SECONDS`), and per-duel call limits (`AI_MAX_CALLS_PER_DUEL`) configured to prevent runaway API usage or quota exhaustion.


---

📡 Signals: [free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
