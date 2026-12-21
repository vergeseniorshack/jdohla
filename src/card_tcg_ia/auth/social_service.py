from __future__ import annotations

import json
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode

from card_tcg_ia.auth.social_models import (
    SocialAccountRecord,
    SocialAuthStartResponse,
    SocialLoginResult,
    SocialProvider,
    VerifiedSocialIdentity,
)
from card_tcg_ia.settings.models import ProfileSettingsPatch, TcgId
from card_tcg_ia.settings.store import SettingsStore


class SocialAuthError(ValueError):
    """Error base de autenticación social."""


class InvalidSocialStateError(SocialAuthError):
    """El state OAuth no existe, expiró o no corresponde al proveedor."""


class SocialLinkingDisabledError(SocialAuthError):
    """Las cuentas locales no pueden vincularse ni sincronizarse con redes sociales."""


@dataclass
class _PendingOAuthState:
    provider: SocialProvider
    initial_tcg_id: TcgId
    nonce: str
    redirect_uri: str
    expires_at: datetime


_PROVIDER_AUTH_BASE_URLS: dict[SocialProvider, str] = {
    "google": "https://accounts.google.com/o/oauth2/v2/auth",
    "microsoft": "https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
    "facebook": "https://www.facebook.com/v19.0/dialog/oauth",
    "apple": "https://appleid.apple.com/auth/authorize",
}

# TODO (OAuth futuro): las credenciales de proveedores aún no están configuradas
# en el entorno; los errores actuales (missing client_id / Invalid App ID) se deben
# a eso, no a un fallo de rutas ni del frontend (authClient.ts ya está listo).
#
# Cuando existan cuentas de desarrollador y credenciales reales:
# - Google: Google Cloud Console -> OAuth 2.0 Client ID (Web application)
# - Microsoft: Microsoft Entra ID / Azure Portal -> App registrations
# - Facebook: Meta for Developers -> App ID (sujeto a revisiones en producción)
# - Apple: Apple Developer -> Identifiers / Services IDs (Sign in with Apple)
#
# Pasos para activar a futuro sin tocar el frontend:
# 1. Validar client_id antes de redirigir (devolver 503/400 claro si falta).
# 2. Registrar redirect_uri de callback en cada consola y guardar IDs en .env
#    (mantener .env fuera de Git y dejar .env.example vacío).
# 3. Recrear solo el servicio api:
#    docker compose -f docker-compose.yml -f docker-compose.frontend.yml up -d --force-recreate api

class SocialAuthService:
    """Gestiona login OAuth/OIDC aislado con Redis (state TTL) y PostgreSQL (cuentas)."""

    def __init__(
        self,
        settings_store: SettingsStore,
        state_ttl_seconds: int = 300,
        dsn: str | None = None,
        redis_client: Any | None = None,
    ) -> None:
        self._settings_store = settings_store
        self._state_ttl_seconds = state_ttl_seconds
        self._dsn = (dsn or "").strip() or None
        self._redis = redis_client
        self._pg_enabled = False

        self._pending_states: dict[str, _PendingOAuthState] = {}
        self._accounts_by_key: dict[tuple[SocialProvider, str], SocialAccountRecord] = {}
        self._accounts_by_id: dict[str, SocialAccountRecord] = {}

        if self._dsn:
            self._init_pg_schema()

    def _init_pg_schema(self) -> None:
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        CREATE TABLE IF NOT EXISTS social_accounts (
                            user_id TEXT PRIMARY KEY,
                            auth_provider TEXT NOT NULL,
                            provider_subject_id TEXT NOT NULL,
                            payload JSONB NOT NULL,
                            UNIQUE (auth_provider, provider_subject_id)
                        )
                        """
                    )
                conn.commit()
            self._pg_enabled = True
        except Exception:
            self._pg_enabled = False

    def _save_pending_state(self, state: str, pending: _PendingOAuthState) -> None:
        if self._redis is not None:
            try:
                raw = json.dumps(
                    {
                        "provider": pending.provider,
                        "initial_tcg_id": pending.initial_tcg_id,
                        "nonce": pending.nonce,
                        "redirect_uri": pending.redirect_uri,
                        "expires_at": pending.expires_at.isoformat(),
                    }
                )
                self._redis.setex(f"oauth:state:{state}", self._state_ttl_seconds, raw)
                return
            except Exception:
                pass
        self._pending_states[state] = pending

    def _pop_pending_state(self, state: str) -> _PendingOAuthState | None:
        if self._redis is not None:
            try:
                key = f"oauth:state:{state}"
                raw = self._redis.get(key)
                if raw is not None:
                    self._redis.delete(key)
                    data = json.loads(raw)
                    return _PendingOAuthState(
                        provider=data["provider"],
                        initial_tcg_id=data["initial_tcg_id"],
                        nonce=data["nonce"],
                        redirect_uri=data["redirect_uri"],
                        expires_at=datetime.fromisoformat(data["expires_at"]),
                    )
            except Exception:
                pass
        return self._pending_states.pop(state, None)

    def _save_account_pg(self, record: SocialAccountRecord) -> None:
        if not self._pg_enabled or not self._dsn:
            return
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO social_accounts (user_id, auth_provider, provider_subject_id, payload)
                        VALUES (%s, %s, %s, %s::jsonb)
                        ON CONFLICT (user_id)
                        DO UPDATE SET payload = EXCLUDED.payload
                        """,
                        (
                            record.user_id,
                            record.auth_provider,
                            record.provider_subject_id,
                            record.model_dump_json(),
                        ),
                    )
                conn.commit()
        except Exception:
            pass

    def _load_account_by_key_pg(
        self, provider: SocialProvider, subject_id: str
    ) -> SocialAccountRecord | None:
        if not self._pg_enabled or not self._dsn:
            return None
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT payload FROM social_accounts
                        WHERE auth_provider = %s AND provider_subject_id = %s
                        """,
                        (provider, subject_id),
                    )
                    row = cur.fetchone()
                    if row is None:
                        return None
                    raw = row[0] if isinstance(row[0], dict) else json.loads(row[0])
                    return SocialAccountRecord.model_validate(raw)
        except Exception:
            return None

    def _load_account_by_id_pg(self, user_id: str) -> SocialAccountRecord | None:
        if not self._pg_enabled or not self._dsn:
            return None
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT payload FROM social_accounts WHERE user_id = %s",
                        (user_id,),
                    )
                    row = cur.fetchone()
                    if row is None:
                        return None
                    raw = row[0] if isinstance(row[0], dict) else json.loads(row[0])
                    return SocialAccountRecord.model_validate(raw)
        except Exception:
            return None

    def _delete_account_pg(self, user_id: str) -> bool:
        if not self._pg_enabled or not self._dsn:
            return False
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM social_accounts WHERE user_id = %s", (user_id,))
                    deleted = cur.rowcount > 0
                conn.commit()
            return deleted
        except Exception:
            return False

    def start_login(
        self,
        provider: SocialProvider,
        initial_tcg_id: TcgId,
        redirect_uri: str,
    ) -> SocialAuthStartResponse:
        state = secrets.token_urlsafe(24)
        nonce = secrets.token_urlsafe(16)
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=self._state_ttl_seconds)

        self._save_pending_state(
            state,
            _PendingOAuthState(
                provider=provider,
                initial_tcg_id=initial_tcg_id,
                nonce=nonce,
                redirect_uri=redirect_uri,
                expires_at=expires_at,
            ),
        )

        query = urlencode(
            {
                "response_type": "code",
                "redirect_uri": redirect_uri,
                "state": state,
                "nonce": nonce,
                "scope": "openid email profile",
            }
        )
        auth_url = f"{_PROVIDER_AUTH_BASE_URLS[provider]}?{query}"

        return SocialAuthStartResponse(
            provider=provider,
            state=state,
            nonce=nonce,
            authorization_url=auth_url,
            initial_tcg_id=initial_tcg_id,
            expires_in_seconds=self._state_ttl_seconds,
        )

    def complete_login(
        self,
        provider: SocialProvider,
        state: str,
        identity: VerifiedSocialIdentity,
    ) -> SocialLoginResult:
        pending = self._pop_pending_state(state)
        now = datetime.now(timezone.utc)
        if pending is None or pending.provider != provider or pending.expires_at < now:
            raise InvalidSocialStateError("Estado OAuth inválido o expirado.")

        if identity.provider != provider:
            raise InvalidSocialStateError("El proveedor de la identidad no coincide.")

        account_key = (provider, identity.provider_subject_id)
        existing = self._accounts_by_key.get(account_key)
        if existing is None:
            existing = self._load_account_by_key_pg(provider, identity.provider_subject_id)
            if existing is not None:
                self._accounts_by_key[account_key] = existing
                self._accounts_by_id[existing.user_id] = existing

        if existing is None:
            user_id = f"soc_{provider}_{secrets.token_hex(8)}"
            display_name = (identity.display_name or f"Duelista-{provider[:3]}").strip()[:32]
            if len(display_name) < 2:
                display_name = "Duelista"

            # Toda cuenta social nueva nace en Nivel 0 (principiante) en el TCG elegido
            record = SocialAccountRecord(
                user_id=user_id,
                auth_provider=provider,
                provider_subject_id=identity.provider_subject_id,
                email=identity.email,
                display_name=display_name,
                avatar_url=identity.avatar_url,
                initial_tcg_id=pending.initial_tcg_id,
                tcg_levels={
                    "duel_monsters": 0,
                    "pokemon": 0,
                    "magic": 0,
                },
                created_at=now,
                last_synced_at=now,
            )
            self._accounts_by_key[account_key] = record
            self._accounts_by_id[user_id] = record
            self._save_account_pg(record)

            # Inicializa las 3 capas de ajustes con el proveedor social
            self._settings_store.patch_profile(
                user_id=user_id,
                patch=ProfileSettingsPatch(
                    display_name=display_name,
                    avatar_url=identity.avatar_url,
                ),
                auth_provider=provider,
            )

            return SocialLoginResult(
                user_id=record.user_id,
                auth_provider=provider,
                is_new_social_account=True,
                initial_tcg_id=record.initial_tcg_id,
                player_level=record.tcg_levels[record.initial_tcg_id],
                display_name=record.display_name,
                email=record.email,
                avatar_url=record.avatar_url,
                last_synced_at=record.last_synced_at,
            )

        # Cuenta social existente: sincroniza solo metadatos permitidos sin tocar progreso
        existing.email = identity.email or existing.email
        existing.last_synced_at = now

        current_settings = self._settings_store.get_or_create(
            existing.user_id, auth_provider=provider
        )
        if current_settings.profile.sync_social_avatar and identity.avatar_url:
            existing.avatar_url = identity.avatar_url
            self._settings_store.patch_profile(
                user_id=existing.user_id,
                patch=ProfileSettingsPatch(avatar_url=identity.avatar_url),
                auth_provider=provider,
            )

        self._save_account_pg(existing)

        return SocialLoginResult(
            user_id=existing.user_id,
            auth_provider=provider,
            is_new_social_account=False,
            initial_tcg_id=existing.initial_tcg_id,
            player_level=existing.tcg_levels[existing.initial_tcg_id],
            display_name=current_settings.profile.display_name,
            email=existing.email,
            avatar_url=existing.avatar_url,
            last_synced_at=existing.last_synced_at,
        )

    def assert_local_linking_forbidden(self, current_auth_provider: str) -> None:
        """Bloquea cualquier intento de vincular una cuenta local con una red social."""
        if current_auth_provider == "local":
            raise SocialLinkingDisabledError(
                "Las cuentas creadas por registro local no pueden sincronizarse con redes sociales."
            )

    def get_account(self, user_id: str) -> SocialAccountRecord | None:
        found = self._accounts_by_id.get(user_id)
        if found is None:
            found = self._load_account_by_id_pg(user_id)
            if found is not None:
                self._accounts_by_id[user_id] = found
                self._accounts_by_key[(found.auth_provider, found.provider_subject_id)] = found
        return found

    def delete_account(self, user_id: str) -> bool:
        record = self._accounts_by_id.pop(user_id, None)
        if record is not None:
            self._accounts_by_key.pop(
                (record.auth_provider, record.provider_subject_id), None
            )
        pg_deleted = self._delete_account_pg(user_id)
        return (record is not None) or pg_deleted