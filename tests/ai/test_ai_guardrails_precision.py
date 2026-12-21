from __future__ import annotations

from typing import Any
import urllib.request

from card_tcg_ia.ai.copilot import TacticalCopilotEngine
from card_tcg_ia.ai.memory import CoachMemoryStore
from card_tcg_ia.ai.models import AIProviderKind
from card_tcg_ia.ai.providers import MultiProviderLLMGateway
from card_tcg_ia.config import AppSettings
from card_tcg_ia.core.models import Card, GameState, PlayerState, Zone


def _make_state(turn: int = 1, game_id: str = "duel-guardrail-01") -> GameState:
    p1 = PlayerState(
        player_id="jaden",
        name="Jaden",
        life_points=4000 - ((turn - 1) * 200),
        zones={
            "hand": Zone(
                name="hand",
                cards=[
                    Card(
                        card_id=f"hero_{turn}",
                        name=f"Elemental HERO Turn {turn}",
                        cost=4,
                        attack=1800,
                        defense=1200,
                    )
                ],
            )
        },
    )
    p2 = PlayerState(player_id="zane", name="Zane", life_points=4000, zones={})
    return GameState(
        game_id=game_id,
        tcg_id="duel_monsters",
        turn=turn,
        turn_number=turn,
        current_phase="main_1",
        active_player_id="jaden",
        players={"jaden": p1, "zane": p2},
    )


def test_cache_hit_does_not_inflate_suggestions_offered() -> None:
    settings = AppSettings(ai_provider="heuristic_local", ai_cooldown_seconds=0)
    memory = CoachMemoryStore(settings=settings, enable_external_io=False)
    copilot = TacticalCopilotEngine(settings=settings, memory=memory)

    state = _make_state(turn=1)
    copilot.advise_on_state(state, player_key="jaden", opponent_key="zane")
    copilot.advise_on_state(state, player_key="jaden", opponent_key="zane")

    profile = memory.get_player_profile("jaden", "duel_monsters")
    assert profile.suggestions_offered == 1


def test_max_calls_per_duel_and_cooldown_guardrails() -> None:
    calls = {"http": 0}

    def fake_gemini(req: urllib.request.Request, timeout: float) -> dict[str, Any]:
        calls["http"] += 1
        return {
            "candidates": [
                {"content": {"parts": [{"text": '{"headline": "Jugada LLM activa", "risk_level": "low"}'}]}}
            ],
            "usageMetadata": {"promptTokenCount": 300, "candidatesTokenCount": 100, "totalTokenCount": 400},
        }

    settings = AppSettings(
        ai_provider="gemini",
        gemini_api_key="valid-key",
        ai_max_calls_per_duel=2,
        ai_cooldown_seconds=30,
    )
    memory = CoachMemoryStore(settings=settings, enable_external_io=False)
    gateway = MultiProviderLLMGateway(settings=settings, transport=fake_gemini)
    copilot = TacticalCopilotEngine(settings=settings, gateway=gateway, memory=memory)

    # Turno 1: pasa al LLM (llamada 1/2) y activa cooldown de 30s
    r1 = copilot.advise_on_state(_make_state(turn=1), player_key="jaden")
    assert r1.telemetry.provider_id == AIProviderKind.GEMINI
    assert calls["http"] == 1

    # Turno 2 inmediato (estado distinto) sin bypass_cache: cae a heurístico por cooldown_active
    r2 = copilot.advise_on_state(_make_state(turn=2), player_key="jaden")
    assert r2.telemetry.fallback_triggered is True
    assert r2.telemetry.fallback_reason == "cooldown_active:30s"
    assert calls["http"] == 1

    # Turno 2 con bypass_cache=True: salta cooldown y consume llamada 2/2
    r3 = copilot.advise_on_state(_make_state(turn=2), player_key="jaden", bypass_cache=True)
    assert r3.telemetry.provider_id == AIProviderKind.GEMINI
    assert calls["http"] == 2

    # Turno 3 (incluso con bypass_cache=True): bloqueado por max_calls_per_duel_exceeded:2
    r4 = copilot.advise_on_state(_make_state(turn=3), player_key="jaden", bypass_cache=True)
    assert r4.telemetry.fallback_triggered is True
    assert r4.telemetry.fallback_reason == "max_calls_per_duel_exceeded:2"
    assert calls["http"] == 2


def test_exact_win_loss_draw_counters_without_rounding_drift() -> None:
    settings = AppSettings(ai_provider="heuristic_local")
    memory = CoachMemoryStore(settings=settings, enable_external_io=False)
    copilot = TacticalCopilotEngine(settings=settings, memory=memory)

    copilot.complete_match_and_learn(player_key="p1", opponent_key="opp", tcg_id="magic", won=True)
    copilot.complete_match_and_learn(player_key="p1", opponent_key="opp", tcg_id="magic", won=False)
    profile, scouting = copilot.complete_match_and_learn(
        player_key="p1", opponent_key="opp", tcg_id="magic", won=False, is_draw=True
    )

    assert profile.matches_analyzed == 3
    assert profile.wins_count == 1
    assert profile.draws_count == 1
    assert profile.losses_count == 1
    assert profile.win_rate == 33.33

    assert scouting.encounters == 3
    assert scouting.wins_against == 1
    assert scouting.losses_against == 1
    assert scouting.draws_against == 1