# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from typing import Any, Callable

from card_tcg_ia.auth.social_service import SocialAuthService
from card_tcg_ia.menus.service import MenusService
from card_tcg_ia.narrative.service import NarrativeService
from card_tcg_ia.settings.store import SettingsStore


def build_redis_client(session_store: Any) -> Any | None:
    """Inicializa el cliente Redis si existe REDIS_URL y responde al ping."""
    redis_url = (
        os.getenv("REDIS_URL", "").strip()
        or str(getattr(session_store.settings, "redis_url", "") or "").strip()
    )
    if not redis_url:
        return None
    try:
        import redis as _redis_lib

        client = _redis_lib.Redis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=2,
        )
        client.ping()
        return client
    except Exception:
        return None


def _build_pg_connection_factory(dsn: str | None) -> Callable[[], Any] | None:
    """Crea una fábrica de conexiones PostgreSQL compatible con psycopg (v3) o psycopg2."""
    clean_dsn = (dsn or "").strip()
    if not clean_dsn:
        return None

    try:
        import psycopg  # type: ignore[import-not-found]

        return lambda: psycopg.connect(clean_dsn)
    except Exception:
        pass

    try:
        import psycopg2  # type: ignore[import-not-found]

        return lambda: psycopg2.connect(clean_dsn)
    except Exception:
        return None


def issue_social_access_token(login_data: dict[str, Any]) -> str:
    """Emite el mismo JWT/token de sesión que auth_router para cuentas sociales."""
    user_id = str(login_data["user_id"])
    claims = {
        "sub": user_id,
        "user_id": user_id,
        "roles": ["player"],
        "auth_provider": str(login_data["auth_provider"]),
        "is_new_social_account": bool(login_data.get("is_new_social_account", False)),
    }

    try:
        from card_tcg_ia.api.routers import auth_router as auth_mod

        for fn_name in ("create_access_token", "issue_access_token", "_create_access_token"):
            fn = getattr(auth_mod, fn_name, None)
            if callable(fn):
                return str(fn(claims))
    except Exception:
        pass

    try:
        from card_tcg_ia.api.infra import security_guard as guard_mod

        for fn_name in ("create_access_token", "issue_access_token", "encode_token"):
            fn = getattr(guard_mod, fn_name, None)
            if callable(fn):
                return str(fn(claims))
    except Exception:
        pass

    secret = os.getenv("JWT_SECRET_KEY", "dev-secret-change-me").encode("utf-8")
    header = base64.urlsafe_b64encode(
        json.dumps({"alg": "HS256", "typ": "JWT"}).encode("utf-8")
    ).rstrip(b"=")
    payload = base64.urlsafe_b64encode(
        json.dumps({**claims, "iat": int(time.time()), "exp": int(time.time()) + 86400}).encode("utf-8")
    ).rstrip(b"=")
    sig = base64.urlsafe_b64encode(
        hmac.new(secret, header + b"." + payload, hashlib.sha256).digest()
    ).rstrip(b"=")
    return f"{header.decode()}.{payload.decode()}.{sig.decode()}"


def build_platform_services(
    session_store: Any,
) -> tuple[Any | None, SettingsStore, SocialAuthService, MenusService, NarrativeService]:
    """Construye los servicios de plataforma conectados a PostgreSQL y Redis."""
    pg_dsn = getattr(session_store, "pg_dsn", None)
    redis_client = build_redis_client(session_store)
    settings_store = SettingsStore(dsn=pg_dsn)
    social_auth_service = SocialAuthService(
        settings_store=settings_store,
        dsn=pg_dsn,
        redis_client=redis_client,
    )
    menus_service = MenusService(
        settings_store=settings_store,
        social_auth_service=social_auth_service,
        dsn=pg_dsn,
    )
    narrative_service = NarrativeService(
        connection_factory=_build_pg_connection_factory(pg_dsn),
    )
    return (
        redis_client,
        settings_store,
        social_auth_service,
        menus_service,
        narrative_service,
    )