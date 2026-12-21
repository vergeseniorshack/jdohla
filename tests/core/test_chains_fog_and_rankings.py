from __future__ import annotations

import urllib.request
from typing import Any

from fastapi.testclient import TestClient

from card_tcg_ia.ai.copilot import TacticalCopilotEngine
from card_tcg_ia.ai.memory import CoachMemoryStore
from card_tcg_ia.ai.providers import MultiProviderLLMGateway
from card_tcg_ia.api.app import app
from card_tcg_ia.api.routers.auth_router import get_account_store
from card_tcg_ia.auth.store import UserAccountStore
from card_tcg_ia.config import AppSettings
from card_tcg_ia.core.chains import (
    ChainLinkItem,
    can_respond_in_chain,
    simulate_chain_resolution,
)
from card_tcg_ia.core.fog_of_war import apply_fog_of_war
from card_tcg_ia.core.models import Card, GameState, PlayerState, Zone
from card_tcg_ia.notifications.mailer import NotificationMailer, SMTPConfig, SMTPProviderPreset


def test_fog_of_war_hides_opponent_hand_and_facedown_cards() -> None:
    state = GameState(
        game_id="fog-1",
        tcg_id="duel_monsters",
        turn=2,
        phase="main_1",
        active_player_id="p1",
        players={
            "p1": PlayerState(
                player_id="p1",
                name="Akira",
                resources={"lp": 8000},
                zones={
                    "hand": Zone(name="hand", cards=[Card(card_id="dm-1", name="Dark Magician", atk=2500)]),
                },
            ),
            "p2": PlayerState(
                player_id="p2",
                name="Kuro",
                resources={"lp": 8000},
                zones={
                    "hand": Zone(name="hand", cards=[Card(card_id="secret-hand", name="Mirror Force")]),
                    "spell_trap_zone": Zone(
                        name="spell_trap_zone",
                        cards=[
                            Card(card_id="set-trap", name="Solemn Judgment", position="SET"),
                            Card(card_id="open-spell", name="Swords of Revealing Light", position="FACEUP"),
                        ],
                    ),
                },
            ),
        },
    )

    p1_view = apply_fog_of_war(state, "p1")
    assert p1_view.players["p1"].zones["hand"].cards[0].name == "Dark Magician"
    assert p1_view.players["p2"].zones["hand"].cards[0].name == "Carta Oculta"
    assert p1_view.players["p2"].zones["spell_trap_zone"].cards[0].name == "Carta Oculta"
    assert p1_view.players["p2"].zones["spell_trap_zone"].cards[1].name == "Swords of Revealing Light"


def test_chain_resolution_lifo_negation_and_spell_speed_rules() -> None:
    cl1 = ChainLinkItem(
        link_number=1,
        controller_id="p1",
        card_id="raigeki",
        card_name="Raigeki",
        effect_text="Destruye todos los monstruos del rival.",
        speed=1,
        effect_category="destroy",
    )
    # Spell Speed 1 no puede encadenarse a CL1
    ok_ss1, _ = can_respond_in_chain(
        "duel_monsters", existing_chain=[cl1], candidate_speed=1, is_active_turn_player=False
    )
    assert ok_ss1 is False

    # Counter Trap (Spell Speed 3) sí puede responder y negar CL1
    ok_ss3, _ = can_respond_in_chain(
        "duel_monsters", existing_chain=[cl1], candidate_speed=3, is_active_turn_player=False
    )
    assert ok_ss3 is True

    cl2 = ChainLinkItem(
        link_number=2,
        controller_id="p2",
        card_id="solemn",
        card_name="Solemn Judgment",
        effect_text="Niega la activación de la carta anterior.",
        speed=3,
        effect_category="negate",
    )
    report = simulate_chain_resolution("duel_monsters", [cl1, cl2])
    assert report.resolution_direction == "LIFO"
    assert report.steps[0].card_name == "Solemn Judgment"
    assert report.steps[0].negated is False
    assert report.steps[1].card_name == "Raigeki"
    assert report.steps[1].negated is True


def test_copilot_uses_player_byok_api_key_without_leaking_opponent_hand() -> None:
    captured_headers: dict[str, str] = {}
    captured_bodies: list[str] = []

    def fake_transport(req: urllib.request.Request, timeout: float) -> dict[str, Any]:
        for k, v in req.header_items():
            captured_headers[k.lower()] = v
        raw_data = req.data.decode("utf-8") if isinstance(req.data, bytes) else ""
        captured_bodies.append(raw_data)
        return {
            "choices": [
                {
                    "message": {
                        "content": '{"headline": "Forzar backrow primero", "action_type": "BAIT_TRAP", "risk_level": "medium"}'
                    }
                }
            ],
            "usage": {"prompt_tokens": 110, "completion_tokens": 45, "total_tokens": 155},
        }

    # El servidor NO tiene OPENAI_API_KEY global, pero el jugador trae la suya (BYOK)
    settings = AppSettings(ai_provider="openai", openai_api_key=None, ai_cooldown_seconds=0)
    gateway = MultiProviderLLMGateway(settings=settings, transport=fake_transport)
    memory = CoachMemoryStore(settings=settings, enable_external_io=False)
    copilot = TacticalCopilotEngine(settings=settings, gateway=gateway, memory=memory)

    state = GameState(
        game_id="byok-duel-1",
        tcg_id="duel_monsters",
        turn=2,
        phase="main_1",
        active_player_id="p1",
        players={
            "p1": PlayerState(player_id="p1", name="Akira", resources={"lp": 8000}, zones={}),
            "p2": PlayerState(
                player_id="p2",
                name="Kuro",
                resources={"lp": 8000},
                zones={
                    "hand": Zone(
                        name="hand",
                        cards=[Card(card_id="ultra-secret-99", name="UltraSecretBossCard")],
                    )
                },
            ),
        },
    )

    advice = copilot.advise_on_state(
        state,
        player_key="p1",
        provider_override="openai",
        user_api_key="sk-player-personal-byok-12345",
    )
    assert advice.telemetry.fallback_triggered is False
    assert captured_headers.get("authorization") == "Bearer sk-player-personal-byok-12345"
    assert "UltraSecretBossCard" not in captured_bodies[0]


def test_dashboard_tracks_elo_and_most_and_least_used_cards() -> None:
    settings = AppSettings(
        jwt_secret_key="test-jwt-secret-key-with-at-least-32-bytes",
        master_encryption_key="test-master-vault-key-at-least-32-bytes",
    )
    mailer = NotificationMailer(config=SMTPConfig.from_provider(SMTPProviderPreset.GMAIL, enabled=False))
    store = UserAccountStore(settings=settings, mailer=mailer, enable_external_io=False)
    app.dependency_overrides[get_account_store] = lambda: store
    client = TestClient(app)

    try:
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "alias": "JoeyWheeler",
                "first_name": "Katsuya",
                "last_name": "Jonouchi",
                "nationality": "CO",
                "birth_date": "1999-01-25",
                "email": "joey@duelist.co",
                "password": "RedEyesBlack#2026!",
                "confirm_password": "RedEyesBlack#2026!",
                "preferred_tcgs": ["duel_monsters"],
                "terms_accepted": True,
            },
        )
        assert reg.status_code == 201
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        deck = [
            {"card_id": "c-redeyes", "card_name": "Red-Eyes Black Dragon"},
            {"card_id": "c-timewiz", "card_name": "Time Wizard"},
            {"card_id": "c-benchwarmer", "card_name": "Swordsman of Landstar"},
        ]

        # Dos victorias jugando siempre Red-Eyes y nunca Swordsman of Landstar
        for _ in range(2):
            m = client.post(
                "/api/v1/auth/me/matches",
                headers=headers,
                json={
                    "tcg_id": "duel_monsters",
                    "outcome": "win",
                    "opponent_elo": 1250,
                    "deck_cards": deck,
                    "played_card_ids": ["c-redeyes"],
                },
            )
            assert m.status_code == 200

        dash = client.get("/api/v1/auth/me/dashboard", headers=headers).json()
        assert dash["total_wins"] == 2
        assert dash["rankings_by_tcg"][0]["elo_rating"] > 1200
        assert dash["most_used_card"]["card_name"] == "Red-Eyes Black Dragon"
        assert dash["least_used_card"]["card_name"] in {"Time Wizard", "Swordsman of Landstar"}
    finally:
        app.dependency_overrides.clear()