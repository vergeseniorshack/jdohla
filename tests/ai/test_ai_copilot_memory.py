# free signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from typing import Any
import urllib.request

from card_tcg_ia.ai.copilot import TacticalCopilotEngine
from card_tcg_ia.ai.memory import CoachMemoryStore
from card_tcg_ia.ai.models import (
    OrbVisualState,
    RiskLevel,
    TournamentRoundInsight,
)
from card_tcg_ia.ai.providers import MultiProviderLLMGateway
from card_tcg_ia.ai.tcg_prompts import build_compact_board_digest
from card_tcg_ia.config import AppSettings
from card_tcg_ia.core.models import Card, GameState, PlayerState, Zone


def _build_sample_duel_state(p1_lp: int = 8000) -> GameState:
    p1 = PlayerState(
        player_id="yugi",
        name="Yugi",
        life_points=p1_lp,
        zones={
            "hand": Zone(
                name="hand",
                cards=[Card(card_id="c1", name="Dark Magician", cost=7, attack=2500, defense=2100)],
            ),
            "field": Zone(
                name="field",
                cards=[Card(card_id="c2", name="Kuriboh", cost=1, attack=300, defense=200)],
            ),
        },
    )
    p2 = PlayerState(
        player_id="kaiba",
        name="Kaiba",
        life_points=8000,
        zones={
            "hand": Zone(
                name="hand",
                cards=[Card(card_id="secret_1", name="Secret Hand Trap", cost=3)],
            ),
            "field": Zone(
                name="field",
                cards=[
                    Card(
                        card_id="c3",
                        name="Blue-Eyes White Dragon",
                        cost=8,
                        attack=3000,
                        defense=2500,
                    )
                ],
            ),
        },
    )
    return GameState(
        game_id="duel-test-001",
        tcg_id="duel_monsters",
        turn_number=3,
        current_phase="main_1",
        active_player_id="yugi",
        players={"yugi": p1, "kaiba": p2},
    )


def test_board_digest_hides_opponent_private_hand() -> None:
    state = _build_sample_duel_state()
    digest = build_compact_board_digest(state, perspective_player_id="yugi")

    yugi_zones = digest["players"]["yugi"]["visible_zones"]
    kaiba_zones = digest["players"]["kaiba"]["visible_zones"]

    assert "hand" in yugi_zones
    assert any("Dark Magician" in item for item in yugi_zones["hand"])
    assert "hand" not in kaiba_zones
    assert any("Blue-Eyes White Dragon" in item for item in kaiba_zones["field"])


def test_copilot_caches_advice_and_triggers_danger_orb_on_low_lp() -> None:
    call_counter = {"count": 0}

    def fake_gemini_transport(req: urllib.request.Request, timeout: float) -> dict[str, Any]:
        call_counter["count"] += 1
        return {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": (
                                    '{"headline": "Activa defensa inmediata contra Blue-Eyes", '
                                    '"action_type": "DEFEND_WITH_EFFECT", '
                                    '"card_name": "Kuriboh", '
                                    '"risk_level": "critical", '
                                    '"opponent_read": "Kaiba buscará ataque directo letal", '
                                    '"win_probability_estimate": 0.41}'
                                )
                            }
                        ]
                    }
                }
            ],
            "usageMetadata": {
                "promptTokenCount": 390,
                "candidatesTokenCount": 120,
                "totalTokenCount": 510,
            },
        }

    settings = AppSettings(ai_provider="gemini", gemini_api_key="key-ok")
    memory = CoachMemoryStore(settings=settings, enable_external_io=False)
    gateway = MultiProviderLLMGateway(settings=settings, transport=fake_gemini_transport)
    copilot = TacticalCopilotEngine(settings=settings, gateway=gateway, memory=memory)

    low_lp_state = _build_sample_duel_state(p1_lp=1200)

    first = copilot.advise_on_state(low_lp_state, player_key="yugi", opponent_key="kaiba")
    second = copilot.advise_on_state(low_lp_state, player_key="yugi", opponent_key="kaiba")

    assert call_counter["count"] == 1  # La segunda llamada salió de caché sin gastar tokens
    assert first.orb_state == OrbVisualState.DANGER_ALERT
    assert first.risk_level == RiskLevel.CRITICAL
    assert second.headline == first.headline

    summary = memory.get_telemetry_summary()
    assert summary["total_calls"] == 1
    assert summary["total_tokens"] == 510


def test_copilot_learns_from_matches_and_tournament_rounds() -> None:
    settings = AppSettings(ai_provider="heuristic_local")
    memory = CoachMemoryStore(settings=settings, enable_external_io=False)
    copilot = TacticalCopilotEngine(settings=settings, memory=memory)

    profile, scouting = copilot.complete_match_and_learn(
        player_key="ash_01",
        opponent_key="gary_01",
        tcg_id="pokemon",
        won=True,
        detected_playstyle="tempo_prize_race",
        player_archetype="Charizard ex",
        opponent_archetype="Gardevoir ex",
        new_mistakes=["bajar Pokémon ex frágil a banca sin necesidad"],
        new_strengths=["gestión óptima de Boss's Orders"],
        opponent_patterns=["guarda Iono para cuando queda a 2 premios"],
        opponent_threats=["Gardevoir ex"],
    )

    assert profile.matches_analyzed == 1
    assert profile.win_rate == 100.0
    assert "Charizard ex" in profile.preferred_archetypes
    assert scouting.wins_against == 1
    assert scouting.detected_archetype == "Gardevoir ex"

    copilot.record_tournament_round(
        TournamentRoundInsight(
            tournament_key="regional_cali_2026",
            player_key="ash_01",
            tcg_id="pokemon",
            round_number=1,
            deck_archetype="Charizard ex",
            opponent_archetype="Gardevoir ex",
            result="win",
            mvp_cards=["Charizard ex", "Rare Candy"],
            sideboard_recommendations=["Lost Vacuum"],
            coach_notes="Excelente control del Estadio rival.",
        )
    )
    rounds = memory.list_tournament_insights("regional_cali_2026", player_key="ash_01")
    assert len(rounds) == 1
    assert rounds[0].result == "win"
    assert copilot.mcp_bridge.handle_jsonrpc(
        {
            "jsonrpc": "2.0",
            "id": 9,
            "method": "tools/call",
            "params": {
                "name": "get_player_and_opponent_memory",
                "arguments": {
                    "player_key": "ash_01",
                    "opponent_key": "gary_01",
                    "tcg_id": "pokemon",
                },
            },
        }
    )["result"]["structuredContent"]["player_profile"]["win_rate"] == 100.0