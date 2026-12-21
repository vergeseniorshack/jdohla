from __future__ import annotations

import urllib.error
import urllib.request
from typing import Any

from fastapi.testclient import TestClient

from card_tcg_ia.ai.agents import ExternalAgentHub
from card_tcg_ia.ai.copilot import TacticalCopilotEngine
from card_tcg_ia.ai.memory import CoachMemoryStore
from card_tcg_ia.ai.models import AIProviderKind, AssistantMode
from card_tcg_ia.ai.providers import MultiProviderLLMGateway
from card_tcg_ia.api import app as app_module
from card_tcg_ia.api.app import _ACTIVE_SESSIONS, SESSION_STORE, app
from card_tcg_ia.config import AppSettings
from card_tcg_ia.core.models import Card, GameState, PlayerState, Zone

client = TestClient(app)


def _sample_state(game_id: str = "edge-duel-1", turn: int = 1) -> GameState:
    p1 = PlayerState(
        player_id="yugi",
        name="Yugi",
        life_points=4000,
        zones={
            "hand": Zone(
                name="hand",
                cards=[
                    Card(
                        card_id=f"dm_{turn}",
                        name="Dark Magician",
                        cost=7,
                        attack=2500,
                        defense=2100,
                    )
                ],
            )
        },
    )
    p2 = PlayerState(player_id="kaiba", name="Kaiba", life_points=4000, zones={})
    return GameState(
        game_id=game_id,
        tcg_id="duel_monsters",
        turn=turn,
        current_phase="main_1",
        active_player_id="yugi",
        players={"yugi": p1, "kaiba": p2},
    )


def test_duel_quota_endpoint_and_limit_enforcement() -> None:
    create_resp = client.post("/api/v1/duels", json={"tcg_id": "duel_monsters"})
    assert create_resp.status_code == 200
    game_id = create_resp.json()["game_id"]

    quota_initial = client.get(f"/api/v1/duels/{game_id}/ai/quota")
    assert quota_initial.status_code == 200
    data = quota_initial.json()
    assert data["game_id"] == game_id
    assert data["llm_calls_used"] == 0
    assert data["remaining_llm_calls"] == data["max_calls_per_duel"]

    settings = AppSettings(
        ai_provider="gemini",
        gemini_api_key="test-key",
        ai_max_calls_per_duel=1,
        ai_cooldown_seconds=0,
    )
    memory = CoachMemoryStore(settings=settings, enable_external_io=False)

    def ok_transport(req: urllib.request.Request, timeout: float) -> dict[str, Any]:
        return {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": '{"headline": "Invocar en ataque", "action_type": "NORMAL_SUMMON", "risk_level": "low"}'
                            }
                        ]
                    }
                }
            ],
            "usageMetadata": {"promptTokenCount": 120, "candidatesTokenCount": 60, "totalTokenCount": 180},
        }

    gateway = MultiProviderLLMGateway(settings=settings, transport=ok_transport)
    copilot = TacticalCopilotEngine(settings=settings, gateway=gateway, memory=memory)

    first = copilot.advise_on_state(_sample_state(game_id=game_id, turn=1))
    assert first.telemetry.provider_id == AIProviderKind.GEMINI
    assert first.telemetry.fallback_triggered is False
    assert memory.get_duel_llm_call_count(game_id) == 1

    second = copilot.advise_on_state(_sample_state(game_id=game_id, turn=2))
    assert second.telemetry.fallback_triggered is True
    assert second.telemetry.fallback_reason == "max_calls_per_duel_exceeded:1"


def test_external_provider_http_error_falls_back_gracefully() -> None:
    def failing_transport(req: urllib.request.Request, timeout: float) -> dict[str, Any]:
        raise urllib.error.HTTPError(
            url="https://example.invalid/v1/chat",
            code=429,
            msg="Too Many Requests",
            hdrs={},  # type: ignore[arg-type]
            fp=None,
        )

    settings = AppSettings(
        ai_provider="groq",
        groq_api_key="gsk_test_key",
        ai_fallback_to_heuristic=True,
        ai_cooldown_seconds=0,
    )
    memory = CoachMemoryStore(settings=settings, enable_external_io=False)
    gateway = MultiProviderLLMGateway(settings=settings, transport=failing_transport)
    copilot = TacticalCopilotEngine(settings=settings, gateway=gateway, memory=memory)

    advice = copilot.advise_on_state(
        _sample_state(game_id="edge-http-429", turn=1),
        mode=AssistantMode.OPPONENT_READ,
    )
    assert advice.telemetry.fallback_triggered is True
    assert advice.telemetry.fallback_reason is not None
    assert "429" in advice.telemetry.fallback_reason or "HTTPError" in advice.telemetry.fallback_reason
    assert memory.get_duel_llm_call_count("edge-http-429") == 0


def test_external_agent_hub_fallback_when_api_key_missing() -> None:
    settings = AppSettings(ai_agent_connector="perplexity", perplexity_api_key="")
    hub = ExternalAgentHub(settings=settings)
    res = hub.research_metagame(tcg_id="magic", query="Top control decks")
    assert res.telemetry.fallback_triggered is True
    assert res.summary


def test_live_postgres_telemetry_and_redis_roundtrip_when_connected() -> None:
    infra = app_module._check_infrastructure()
    if infra["postgres"] != "connected" or infra["redis"] != "connected":
        return

    game_id = "edge-live-roundtrip-01"
    state = _sample_state(game_id=game_id, turn=3)
    SESSION_STORE.save_duel(tcg_id="duel_monsters", state=state, narration=["Inicio de prueba en vivo"])

    r_client = SESSION_STORE._redis_client()
    assert r_client is not None
    assert r_client.get(f"tcg:duel:session:{game_id}") is not None

    # Borrar Redis y RAM para validar lectura directa desde PostgreSQL
    r_client.delete(f"tcg:duel:session:{game_id}")
    _ACTIVE_SESSIONS.pop(game_id, None)
    SESSION_STORE._ram_snapshots.pop(game_id, None)

    restored = SESSION_STORE.load_duel_envelope(game_id)
    assert restored is not None
    assert restored["game_id"] == game_id
    assert restored["turn_number"] == 3

    # Limpiar fila de prueba de PostgreSQL
    import psycopg

    with psycopg.connect(SESSION_STORE.pg_dsn, connect_timeout=2) as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM duel_sessions WHERE game_id = %s", (game_id,))
        conn.commit()

def test_live_postgres_telemetry_and_redis_roundtrip_when_connected() -> None:
    infra = app_module._check_infrastructure()
    if infra["postgres"] != "connected" or infra["redis"] != "connected":
        return

    game_id = "edge-live-roundtrip-01"
    r_client = SESSION_STORE._redis_client()

    try:
        state = _sample_state(game_id=game_id, turn=3)
        SESSION_STORE.save_duel(
            tcg_id="duel_monsters",
            state=state,
            narration=["Inicio de prueba en vivo"],
        )

        assert r_client is not None
        assert r_client.get(f"tcg:duel:session:{game_id}") is not None

        # Borrar Redis y RAM para validar lectura directa desde PostgreSQL
        r_client.delete(f"tcg:duel:session:{game_id}")
        _ACTIVE_SESSIONS.pop(game_id, None)
        SESSION_STORE._ram_snapshots.pop(game_id, None)

        restored = SESSION_STORE.load_duel_envelope(game_id)
        assert restored is not None
        assert restored["game_id"] == game_id
        assert restored["turn_number"] == 3
    finally:
        if r_client is not None:
            r_client.delete(f"tcg:duel:session:{game_id}")
        _ACTIVE_SESSIONS.pop(game_id, None)
        SESSION_STORE._ram_snapshots.pop(game_id, None)

        import psycopg

        with psycopg.connect(SESSION_STORE.pg_dsn, connect_timeout=2) as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM duel_sessions WHERE game_id = %s", (game_id,))
            conn.commit()        