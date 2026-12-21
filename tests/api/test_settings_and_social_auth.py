# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Response
from fastapi.testclient import TestClient

from card_tcg_ia.api.infra.idempotency import IdempotencyContext
from card_tcg_ia.api.routers.settings_router import build_settings_router
from card_tcg_ia.api.routers.social_auth_router import build_social_auth_router
from card_tcg_ia.auth.social_service import SocialAuthService
from card_tcg_ia.settings.store import SettingsStore


class _FakeIdempotencyStore:
    def __init__(self) -> None:
        self._cache: dict[tuple[str, str, str], dict[str, Any]] = {}
        self.calls: list[tuple[str, str | None]] = []

    def execute(
        self,
        *,
        ctx: IdempotencyContext,
        endpoint_scope: str,
        actor_id: str,
        payload: Any,
        response: Response,
        operation: Any,
    ) -> dict[str, Any]:
        _ = payload
        key = ctx.idempotency_key.strip() if ctx.idempotency_key else None
        self.calls.append((endpoint_scope, key))
        if key:
            cache_key = (endpoint_scope, actor_id, key)
            if cache_key in self._cache:
                response.headers["X-Idempotent-Replay"] = "true"
                return dict(self._cache[cache_key])
            result = operation()
            self._cache[cache_key] = dict(result)
            return result
        return operation()


def _make_client() -> tuple[
    TestClient, SettingsStore, SocialAuthService, _FakeIdempotencyStore, list[str]
]:
    settings_store = SettingsStore()
    social_service = SocialAuthService(settings_store=settings_store)
    idem = _FakeIdempotencyStore()
    deleted_cascade_ids: list[str] = []

    app = FastAPI()
    app.include_router(
        build_settings_router(
            settings_store=settings_store,
            idempotency_store=idem,  # type: ignore[arg-type]
            social_auth_service=social_service,
            on_account_deleted=deleted_cascade_ids.append,
        )
    )
    app.include_router(
        build_social_auth_router(
            social_auth_service=social_service,
            idempotency_store=idem,  # type: ignore[arg-type]
        )
    )
    return TestClient(app), settings_store, social_service, idem, deleted_cascade_ids


def test_settings_three_layers_and_idempotent_patch() -> None:
    client, _, _, _, _ = _make_client()

    # 1. Defaults completos en GET /me
    me = client.get("/api/v1/settings/me", params={"user_id": "player-1"})
    assert me.status_code == 200
    data = me.json()
    assert data["profile"]["locale"] == "es"
    assert data["game"]["theme"] == "dark"
    assert data["tcg"]["magic"]["auto_tap_lands"] is True

    # 2. PATCH perfil con idempotencia
    p1 = client.patch(
        "/api/v1/settings/profile",
        json={"user_id": "player-1", "patch": {"display_name": "KaibaPro", "locale": "en"}},
        headers={"Idempotency-Key": "prof-1"},
    )
    p2 = client.patch(
        "/api/v1/settings/profile",
        json={"user_id": "player-1", "patch": {"display_name": "KaibaPro", "locale": "en"}},
        headers={"Idempotency-Key": "prof-1"},
    )
    assert p1.status_code == 200
    assert p2.status_code == 200
    assert p2.headers.get("X-Idempotent-Replay") == "true"
    assert p1.json()["profile"]["display_name"] == "KaibaPro"

    # 3. PATCH general cross-TCG
    g = client.patch(
        "/api/v1/settings/game",
        json={"user_id": "player-1", "patch": {"master_volume": 40, "mentor_detail_level": "technical"}},
        headers={"Idempotency-Key": "game-1"},
    )
    assert g.status_code == 200
    assert g.json()["game"]["master_volume"] == 40
    assert g.json()["game"]["mentor_detail_level"] == "technical"

    # 4. PATCH específico por TCG (Magic) + validación estricta 422
    m = client.patch(
        "/api/v1/settings/tcg/magic",
        json={"user_id": "player-1", "settings": {"full_control_mode": True, "phase_stops": ["upkeep", "end"]}},
        headers={"Idempotency-Key": "tcg-magic-1"},
    )
    assert m.status_code == 200
    assert m.json()["tcg"]["magic"]["full_control_mode"] is True
    assert m.json()["tcg"]["magic"]["phase_stops"] == ["upkeep", "end"]

    bad = client.patch(
        "/api/v1/settings/tcg/duel_monsters",
        json={"user_id": "player-1", "settings": {"chain_response_mode": "INVALID_MODE"}},
        headers={"Idempotency-Key": "tcg-ygo-bad"},
    )
    assert bad.status_code == 422


def test_social_login_creates_level_0_account_and_syncs_on_relogin() -> None:
    client, settings_store, _, _, _ = _make_client()

    # 1. Start login con Google eligiendo pokemon
    start = client.post(
        "/api/v1/auth/social/google/start",
        json={"initial_tcg_id": "pokemon", "redirect_uri": "http://localhost:3000/auth/callback"},
    )
    assert start.status_code == 200
    state_1 = start.json()["state"]

    # 2. Callback crea cuenta nueva Nivel 0 aislada
    cb1 = client.post(
        "/api/v1/auth/social/google/callback",
        json={
            "state": state_1,
            "identity": {
                "provider": "google",
                "provider_subject_id": "google-sub-123",
                "email": "duelist@example.com",
                "display_name": "AshK",
                "avatar_url": "https://cdn.example.com/a1.png",
            },
        },
        headers={"Idempotency-Key": "soc-cb-1"},
    )
    assert cb1.status_code == 200
    body1 = cb1.json()
    assert body1["is_new_social_account"] is True
    assert body1["initial_tcg_id"] == "pokemon"
    assert body1["player_level"] == 0
    assert body1["auth_provider"] == "google"
    user_id = body1["user_id"]

    # Reutilizar el mismo state con otra clave de idempotencia falla con 400
    reused = client.post(
        "/api/v1/auth/social/google/callback",
        json={
            "state": state_1,
            "identity": {
                "provider": "google",
                "provider_subject_id": "google-sub-123",
                "email": "duelist@example.com",
            },
        },
        headers={"Idempotency-Key": "soc-cb-reused"},
    )
    assert reused.status_code == 400

    # 3. Reingreso con nuevo state sincroniza avatar pero mantiene cuenta existente
    start2 = client.post(
        "/api/v1/auth/social/google/start",
        json={"initial_tcg_id": "magic", "redirect_uri": "http://localhost:3000/auth/callback"},
    )
    state_2 = start2.json()["state"]

    cb2 = client.post(
        "/api/v1/auth/social/google/callback",
        json={
            "state": state_2,
            "identity": {
                "provider": "google",
                "provider_subject_id": "google-sub-123",
                "email": "duelist@example.com",
                "avatar_url": "https://cdn.example.com/a2.png",
            },
        },
        headers={"Idempotency-Key": "soc-cb-2"},
    )
    assert cb2.status_code == 200
    body2 = cb2.json()
    assert body2["is_new_social_account"] is False
    assert body2["user_id"] == user_id
    assert body2["avatar_url"] == "https://cdn.example.com/a2.png"
    assert settings_store.get_or_create(user_id).profile.avatar_url == "https://cdn.example.com/a2.png"


def test_local_account_cannot_link_social_provider() -> None:
    client, _, _, _, _ = _make_client()

    resp = client.post(
        "/api/v1/auth/social/apple/link",
        json={"current_auth_provider": "local"},
    )
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "SOCIAL_LINKING_DISABLED_FOR_LOCAL_ACCOUNTS"


def test_permanent_account_deletion_works_for_local_and_requires_confirmation() -> None:
    client, settings_store, _, _, cascade_ids = _make_client()

    client.patch(
        "/api/v1/settings/profile",
        json={"user_id": "local-user-1", "patch": {"display_name": "Temporal"}},
        headers={"Idempotency-Key": "prof-del-1"},
    )

    bad = client.request(
        "DELETE",
        "/api/v1/settings/account",
        json={"user_id": "local-user-1", "confirm_phrase": "cancelar"},
        headers={"Idempotency-Key": "del-bad-1"},
    )
    assert bad.status_code == 400

    d1 = client.request(
        "DELETE",
        "/api/v1/settings/account",
        json={"user_id": "local-user-1", "confirm_phrase": "BORRAR"},
        headers={"Idempotency-Key": "del-local-1"},
    )
    d2 = client.request(
        "DELETE",
        "/api/v1/settings/account",
        json={"user_id": "local-user-1", "confirm_phrase": "BORRAR"},
        headers={"Idempotency-Key": "del-local-1"},
    )
    assert d1.status_code == 200
    assert d1.json()["deleted"] is True
    assert d1.json()["permanent"] is True
    assert d1.json()["settings_removed"] is True
    assert d2.headers.get("X-Idempotent-Replay") == "true"
    assert settings_store.delete_user("local-user-1") is False
    assert cascade_ids == ["local-user-1"]


def test_permanent_account_deletion_works_for_social_and_resets_to_level_0() -> None:
    client, _, social_service, _, cascade_ids = _make_client()

    start = client.post(
        "/api/v1/auth/social/microsoft/start",
        json={
            "initial_tcg_id": "duel_monsters",
            "redirect_uri": "http://localhost:3000/auth/callback",
        },
    )
    cb = client.post(
        "/api/v1/auth/social/microsoft/callback",
        json={
            "state": start.json()["state"],
            "identity": {
                "provider": "microsoft",
                "provider_subject_id": "ms-sub-999",
                "email": "yugi@example.com",
                "display_name": "Yugi",
            },
        },
        headers={"Idempotency-Key": "ms-cb-1"},
    )
    old_user_id = cb.json()["user_id"]

    deleted = client.request(
        "DELETE",
        "/api/v1/settings/account",
        json={"user_id": old_user_id, "confirm_phrase": "DELETE"},
        headers={"Idempotency-Key": "del-ms-1"},
    )
    assert deleted.status_code == 200
    assert deleted.json()["social_account_removed"] is True
    assert social_service.get_account(old_user_id) is None
    assert cascade_ids == [old_user_id]

    start2 = client.post(
        "/api/v1/auth/social/microsoft/start",
        json={
            "initial_tcg_id": "magic",
            "redirect_uri": "http://localhost:3000/auth/callback",
        },
    )
    cb2 = client.post(
        "/api/v1/auth/social/microsoft/callback",
        json={
            "state": start2.json()["state"],
            "identity": {
                "provider": "microsoft",
                "provider_subject_id": "ms-sub-999",
                "email": "yugi@example.com",
            },
        },
        headers={"Idempotency-Key": "ms-cb-2"},
    )
    assert cb2.status_code == 200
    assert cb2.json()["is_new_social_account"] is True
    assert cb2.json()["player_level"] == 0
    assert cb2.json()["user_id"] != old_user_id

def test_social_callback_issues_session_token() -> None:
    settings_store = SettingsStore()
    social_service = SocialAuthService(settings_store=settings_store)
    idem = _FakeIdempotencyStore()

    app = FastAPI()
    app.include_router(
        build_social_auth_router(
            social_auth_service=social_service,
            idempotency_store=idem,  # type: ignore[arg-type]
            token_issuer=lambda data: f"jwt-for-{data['user_id']}",
        )
    )
    client = TestClient(app)

    start = client.post(
        "/api/v1/auth/social/apple/start",
        json={"initial_tcg_id": "magic", "redirect_uri": "http://localhost:3000/auth/callback"},
    )
    cb = client.post(
        "/api/v1/auth/social/apple/callback",
        json={
            "state": start.json()["state"],
            "identity": {
                "provider": "apple",
                "provider_subject_id": "apple-sub-jwt-1",
                "display_name": "Jace",
            },
        },
        headers={"Idempotency-Key": "apple-jwt-1"},
    )
    assert cb.status_code == 200
    body = cb.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"] == f"jwt-for-{body['user_id']}"

class _FakeRedisClient:
    def __init__(self) -> None:
        self.store: dict[str, tuple[int, str]] = {}
        self.deleted_keys: list[str] = []

    def setex(self, key: str, ttl: int, value: str) -> bool:
        self.store[key] = (ttl, value)
        return True

    def get(self, key: str) -> str | None:
        item = self.store.get(key)
        return item[1] if item is not None else None

    def delete(self, key: str) -> int:
        self.deleted_keys.append(key)
        return 1 if self.store.pop(key, None) is not None else 0


def test_social_oauth_state_uses_redis_with_ttl_and_single_use() -> None:
    fake_redis = _FakeRedisClient()
    settings_store = SettingsStore()
    social_service = SocialAuthService(
        settings_store=settings_store,
        state_ttl_seconds=180,
        redis_client=fake_redis,
    )
    idem = _FakeIdempotencyStore()

    app = FastAPI()
    app.include_router(
        build_social_auth_router(
            social_auth_service=social_service,
            idempotency_store=idem,  # type: ignore[arg-type]
        )
    )
    client = TestClient(app)

    # 1. Start guarda el state en Redis con el TTL configurado (180s)
    start = client.post(
        "/api/v1/auth/social/google/start",
        json={"initial_tcg_id": "duel_monsters", "redirect_uri": "http://localhost:3000/auth/callback"},
    )
    assert start.status_code == 200
    state = start.json()["state"]
    redis_key = f"oauth:state:{state}"
    assert redis_key in fake_redis.store
    assert fake_redis.store[redis_key][0] == 180

    # 2. Callback consume y elimina el state de Redis
    cb = client.post(
        "/api/v1/auth/social/google/callback",
        json={
            "state": state,
            "identity": {
                "provider": "google",
                "provider_subject_id": "google-redis-sub-1",
                "display_name": "KaibaRedis",
            },
        },
        headers={"Idempotency-Key": "redis-cb-1"},
    )
    assert cb.status_code == 200
    assert redis_key not in fake_redis.store
    assert redis_key in fake_redis.deleted_keys

    # 3. Reintentar con el mismo state ya consumido falla con 400
    replay = client.post(
        "/api/v1/auth/social/google/callback",
        json={
            "state": state,
            "identity": {
                "provider": "google",
                "provider_subject_id": "google-redis-sub-1",
            },
        },
        headers={"Idempotency-Key": "redis-cb-2"},
    )
    assert replay.status_code == 400