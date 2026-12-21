# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


class AppSettings(BaseModel):
    """Configuración centralizada de infraestructura, seguridad, catálogos, LLMs y Agentes."""

    # Infraestructura base
    app_env: str = Field(default="development")
    api_host: str = Field(default="0.0.0.0")
    api_port: int = Field(default=8000)
    database_url: str = Field(
        default="postgresql+psycopg://tcg_admin:tcg_dev_secret@localhost:5432/card_tcg_ia"
    )
    redis_url: str = Field(default="redis://localhost:6379/0")
    catalog_cache_dir: Path = Field(default=Path(".cache"))
    catalog_ttl_seconds: int = Field(default=86400)
    pokemon_tcg_api_key: str | None = Field(default=None)

    # Seguridad, Autenticación JWT y Bóveda BYOK
    jwt_secret_key: str = Field(
        default="dev-only-change-me-jwt-secret-key-min-32-bytes-long"
    )
    jwt_access_expire_minutes: int = Field(default=30)
    jwt_refresh_expire_days: int = Field(default=14)
    master_encryption_key: str = Field(
        default="dev-only-change-me-master-vault-key-32-bytes"
    )
    auth_max_failed_attempts: int = Field(default=5)
    auth_lockout_minutes: int = Field(default=15)
    auth_min_age_years: int = Field(default=13)

    # Selección y guardrails del Asistente IA
    ai_provider: str = Field(default="gemini")
    ai_model: str = Field(default="gemini-2.5-flash")
    ai_agent_connector: str = Field(default="none")
    ai_fallback_to_heuristic: bool = Field(default=True)
    ai_timeout_seconds: float = Field(default=12.0)
    ai_max_output_tokens: int = Field(default=400)
    ai_temperature: float = Field(default=0.25)
    ai_cooldown_seconds: int = Field(default=3)
    ai_max_calls_per_duel: int = Field(default=25)

    # Credenciales y endpoints por proveedor LLM
    gemini_api_key: str | None = Field(default=None)
    gemini_base_url: str = Field(default="https://generativelanguage.googleapis.com/v1beta")

    groq_api_key: str | None = Field(default=None)
    groq_base_url: str = Field(default="https://api.groq.com/openai/v1")

    openai_api_key: str | None = Field(default=None)
    openai_base_url: str = Field(default="https://api.openai.com/v1")

    anthropic_api_key: str | None = Field(default=None)
    anthropic_base_url: str = Field(default="https://api.anthropic.com/v1")

    deepseek_api_key: str | None = Field(default=None)
    deepseek_base_url: str = Field(default="https://api.deepseek.com/v1")

    xai_api_key: str | None = Field(default=None)
    xai_base_url: str = Field(default="https://api.x.ai/v1")

    mistral_api_key: str | None = Field(default=None)
    mistral_base_url: str = Field(default="https://api.mistral.ai/v1")

    ollama_base_url: str = Field(default="http://localhost:11434/v1")

    # Credenciales y endpoints de Agentes Externos / MCP
    perplexity_api_key: str | None = Field(default=None)
    perplexity_model: str = Field(default="sonar")
    perplexity_base_url: str = Field(default="https://api.perplexity.ai")

    devin_api_key: str | None = Field(default=None)
    devin_base_url: str = Field(default="https://api.cognition.ai/v1")

    mcp_server_enabled: bool = Field(default=True)
    mcp_bridge_token: str | None = Field(default=None)


def build_settings_from_env() -> AppSettings:
    """Construye AppSettings leyendo las variables de entorno actuales."""
    return AppSettings(
        app_env=os.getenv("APP_ENV", "development"),
        api_host=os.getenv("API_HOST", "0.0.0.0"),
        api_port=int(os.getenv("API_PORT", "8000")),
        database_url=os.getenv(
            "DATABASE_URL",
            "postgresql+psycopg://tcg_admin:tcg_dev_secret@localhost:5432/card_tcg_ia",
        ),
        redis_url=os.getenv("REDIS_URL", "redis://localhost:6379/0"),
        catalog_cache_dir=Path(os.getenv("CATALOG_CACHE_DIR", ".cache")),
        catalog_ttl_seconds=int(os.getenv("CATALOG_TTL_SECONDS", "86400")),
        pokemon_tcg_api_key=os.getenv("POKEMON_TCG_API_KEY") or None,
        jwt_secret_key=os.getenv(
            "JWT_SECRET_KEY", "dev-only-change-me-jwt-secret-key-min-32-bytes-long"
        ),
        jwt_access_expire_minutes=int(os.getenv("JWT_ACCESS_EXPIRE_MINUTES", "30")),
        jwt_refresh_expire_days=int(os.getenv("JWT_REFRESH_EXPIRE_DAYS", "14")),
        master_encryption_key=os.getenv(
            "MASTER_ENCRYPTION_KEY", "dev-only-change-me-master-vault-key-32-bytes"
        ),
        auth_max_failed_attempts=int(os.getenv("AUTH_MAX_FAILED_ATTEMPTS", "5")),
        auth_lockout_minutes=int(os.getenv("AUTH_LOCKOUT_MINUTES", "15")),
        auth_min_age_years=int(os.getenv("AUTH_MIN_AGE_YEARS", "13")),
        ai_provider=os.getenv("AI_PROVIDER", "gemini").strip().lower(),
        ai_model=os.getenv("AI_MODEL", "gemini-2.5-flash").strip(),
        ai_agent_connector=os.getenv("AI_AGENT_CONNECTOR", "none").strip().lower(),
        ai_fallback_to_heuristic=_env_bool("AI_FALLBACK_TO_HEURISTIC", True),
        ai_timeout_seconds=float(os.getenv("AI_TIMEOUT_SECONDS", "12.0")),
        ai_max_output_tokens=int(os.getenv("AI_MAX_OUTPUT_TOKENS", "400")),
        ai_temperature=float(os.getenv("AI_TEMPERATURE", "0.25")),
        ai_cooldown_seconds=int(os.getenv("AI_COOLDOWN_SECONDS", "3")),
        ai_max_calls_per_duel=int(os.getenv("AI_MAX_CALLS_PER_DUEL", "25")),
        gemini_api_key=os.getenv("GEMINI_API_KEY") or None,
        gemini_base_url=os.getenv(
            "GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"
        ),
        groq_api_key=os.getenv("GROQ_API_KEY") or None,
        groq_base_url=os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1"),
        openai_api_key=os.getenv("OPENAI_API_KEY") or None,
        openai_base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY") or None,
        anthropic_base_url=os.getenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com/v1"),
        deepseek_api_key=os.getenv("DEEPSEEK_API_KEY") or None,
        deepseek_base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
        xai_api_key=os.getenv("XAI_API_KEY") or None,
        xai_base_url=os.getenv("XAI_BASE_URL", "https://api.x.ai/v1"),
        mistral_api_key=os.getenv("MISTRAL_API_KEY") or None,
        mistral_base_url=os.getenv("MISTRAL_BASE_URL", "https://api.mistral.ai/v1"),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1"),
        perplexity_api_key=os.getenv("PERPLEXITY_API_KEY") or None,
        perplexity_model=os.getenv("PERPLEXITY_MODEL", "sonar"),
        perplexity_base_url=os.getenv("PERPLEXITY_BASE_URL", "https://api.perplexity.ai"),
        devin_api_key=os.getenv("DEVIN_API_KEY") or None,
        devin_base_url=os.getenv("DEVIN_BASE_URL", "https://api.cognition.ai/v1"),
        mcp_server_enabled=_env_bool("MCP_SERVER_ENABLED", True),
        mcp_bridge_token=os.getenv("MCP_BRIDGE_TOKEN") or None,
    )


@lru_cache(maxsize=1)
def get_settings() -> AppSettings:
    return build_settings_from_env()