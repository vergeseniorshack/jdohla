# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Response
from fastapi.testclient import TestClient

from card_tcg_ia.api.infra.idempotency import IdempotencyContext
from card_tcg_ia.api.routers.menus_router import build_menus_router
from card_tcg_ia.api.routers.settings_router import build_settings_router
from card_tcg_ia.api.routers.social_auth_router import build_social_auth_router
from card_tcg_ia.auth.social_service import SocialAuthService
from card_tcg_ia.menus.service import MenusService
from card_tcg_ia.settings.store import SettingsStore


class _FakeIdempotencyStore:
    def __init__(self) -> None:
        self._cache: dict[tuple[str, str, str], dict[str, Any]] = {}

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
        if key:
            cache_key = (endpoint_scope, actor_id, key)
            if cache_key in self._cache:
                response.headers["X-Idempotent-Replay"] = "true"
                return dict(self._cache[cache_key])
            result = operation()
            self._cache[cache_key] = dict(result)
            return result
        return operation()


def _make_client() -> tuple[TestClient, MenusService, list[tuple[str, str]]]:
    settings_store = SettingsStore()
    social_service = SocialAuthService(settings_store=settings_store)
    menus_service = MenusService(
        settings_store=settings_store,
        social_auth_service=social_service,
        emote_cooldown_seconds=3.0,
    )
    idem = _FakeIdempotencyStore()
    conceded_calls: list[tuple[str, str]] = []

    def _fake_concede(game_id: str, user_id: str) -> dict[str, Any]:
        conceded_calls.append((game_id, user_id))
        return {"game_id": game_id, "winner_player_id": "opponent-1", "victory_reason": f"concede:{user_id}"}

    app = FastAPI()
    app.include_router(
        build_settings_router(
            settings_store=settings_store,
            idempotency_store=idem,  # type: ignore[arg-type]
            social_auth_service=social_service,
            on_account_deleted=menus_service.delete_user_data,
        )
    )
    app.include_router(
        build_social_auth_router(
            social_auth_service=social_service,
            idempotency_store=idem,  # type: ignore[arg-type]
        )
    )
    app.include_router(
        build_menus_router(
            menus_service=menus_service,
            idempotency_store=idem,  # type: ignore[arg-type]
            concede_handler=_fake_concede,
        )
    )
    return TestClient(app), menus_service, conceded_calls


def test_lobby_adapts_to_each_tcg_and_reflects_social_level_0() -> None:
    client, _, _ = _make_client()

    # Crear cuenta social Nivel 0 en pokemon
    start = client.post(
        "/api/v1/auth/social/google/start",
        json={"initial_tcg_id": "pokemon", "redirect_uri": "http://localhost:3000/auth/callback"},
    )
    cb = client.post(
        "/api/v1/auth/social/google/callback",
        json={
            "state": start.json()["state"],
            "identity": {
                "provider": "google",
                "provider_subject_id": "sub-lobby-1",
                "display_name": "Red",
            },
        },
        headers={"Idempotency-Key": "soc-lobby-1"},
    )
    user_id = cb.json()["user_id"]

    # Lobby Pokémon muestra 4 pestañas, Nivel 0 y Academia Pokémon
    pkmn = client.get("/api/v1/menus/lobby/pokemon", params={"user_id": user_id})
    assert pkmn.status_code == 200
    body = pkmn.json()
    assert body["auth_provider"] == "google"
    assert body["mission_hud"]["active_character_level"] == 0
    assert body["training_mentor_label"] == "Academia Pokémon (Training Mentor)"
    assert [t["tab_id"] for t in body["bottom_tabs"]] == ["gate", "pvp_arena", "store", "inventory"]

    # Lobby Duel Monsters y Magic adaptan títulos
    ygo = client.get("/api/v1/menus/lobby/duel_monsters", params={"user_id": user_id})
    mtg = client.get("/api/v1/menus/lobby/magic", params={"user_id": user_id})
    assert ygo.status_code == 200 and ygo.json()["bottom_tabs"][0]["label"] == "Gate"
    assert mtg.status_code == 200 and mtg.json()["bottom_tabs"][0]["label"] == "Planos (PvE)"


def test_news_and_inbox_gift_claim_idempotency() -> None:
    client, _, _ = _make_client()

    news = client.get("/api/v1/menus/news/duel_monsters")
    assert news.status_code == 200
    assert news.json()["count"] >= 2

    inbox = client.get("/api/v1/menus/inbox", params={"user_id": "player-gift-1", "tcg_id": "magic"})
    assert inbox.status_code == 200
    assert inbox.json()["unclaimed_count"] == 1
    gift_id = inbox.json()["gifts"][0]["gift_id"]

    c1 = client.post(
        f"/api/v1/menus/inbox/{gift_id}/claim",
        json={"user_id": "player-gift-1"},
        headers={"Idempotency-Key": "claim-1"},
    )
    c2 = client.post(
        f"/api/v1/menus/inbox/{gift_id}/claim",
        json={"user_id": "player-gift-1"},
        headers={"Idempotency-Key": "claim-1"},
    )
    assert c1.status_code == 200 and c1.json()["claimed"] is True
    assert c2.headers.get("X-Idempotent-Replay") == "true"

    # Reclamar con otra clave falla con 409
    dup = client.post(
        f"/api/v1/menus/inbox/{gift_id}/claim",
        json={"user_id": "player-gift-1"},
        headers={"Idempotency-Key": "claim-2"},
    )
    assert dup.status_code == 409


def test_match_menu_emotes_mute_report_and_concede() -> None:
    client, _, conceded_calls = _make_client()

    # Ajustar Full Control en Magic y verificar que el menú In-Match lo refleja
    client.patch(
        "/api/v1/settings/tcg/magic",
        json={"user_id": "player-m1", "settings": {"full_control_mode": True}},
        headers={"Idempotency-Key": "mtg-fc-1"},
    )

    menu = client.get(
        "/api/v1/menus/match/magic",
        params={"user_id": "player-m1", "mode": "training", "game_id": "magic-game-1"},
    )
    assert menu.status_code == 200
    mdata = menu.json()
    assert mdata["training_mentor_enabled"] is True
    assert mdata["confirm_concede"] is True
    fc_control = next(c for c in mdata["tactical_controls"] if c["control_id"] == "full_control_mode")
    assert fc_control["current_value"] is True

    # Emote válido -> 200, segundo inmediato -> 429 (cooldown), emote de otro TCG -> 400
    e1 = client.post(
        "/api/v1/menus/match/magic-game-1/emote",
        json={"user_id": "player-m1", "tcg_id": "magic", "emote_id": "mtg_your_go"},
    )
    assert e1.status_code == 200

    e2 = client.post(
        "/api/v1/menus/match/magic-game-1/emote",
        json={"user_id": "player-m1", "tcg_id": "magic", "emote_id": "nice"},
    )
    assert e2.status_code == 429

    e_bad = client.post(
        "/api/v1/menus/match/magic-game-1/emote",
        json={"user_id": "player-m1", "tcg_id": "magic", "emote_id": "ygo_trap"},
    )
    assert e_bad.status_code == 400

    # Silenciar oponente
    mute = client.post(
        "/api/v1/menus/match/magic-game-1/mute",
        json={"user_id": "player-m1", "muted": True},
    )
    assert mute.status_code == 200 and mute.json()["opponent_muted"] is True

    # Reportar jugador (auto-reporte -> 400, reporte válido -> 200)
    self_rep = client.post(
        "/api/v1/menus/match/magic-game-1/report",
        json={
            "reporter_user_id": "player-m1",
            "reported_user_id": "player-m1",
            "tcg_id": "magic",
            "reason": "slow_play",
        },
        headers={"Idempotency-Key": "rep-self"},
    )
    assert self_rep.status_code == 400

    rep = client.post(
        "/api/v1/menus/match/magic-game-1/report",
        json={
            "reporter_user_id": "player-m1",
            "reported_user_id": "opponent-1",
            "tcg_id": "magic",
            "reason": "slow_play",
            "details": "Tarda el máximo en cada prioridad",
        },
        headers={"Idempotency-Key": "rep-1"},
    )
    assert rep.status_code == 200

    # Rendirse sin confirmación falla con 400; con confirmed=True cierra la partida
    c_no = client.post(
        "/api/v1/menus/match/magic-game-1/concede",
        json={"user_id": "player-m1", "tcg_id": "magic", "confirmed": False},
        headers={"Idempotency-Key": "concede-no"},
    )
    assert c_no.status_code == 400

    c_yes = client.post(
        "/api/v1/menus/match/magic-game-1/concede",
        json={"user_id": "player-m1", "tcg_id": "magic", "confirmed": True},
        headers={"Idempotency-Key": "concede-yes"},
    )
    assert c_yes.status_code == 200
    assert c_yes.json()["duel_closed"] is True
    assert conceded_calls == [("magic-game-1", "player-m1")]