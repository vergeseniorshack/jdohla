# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from fastapi.testclient import TestClient

from card_tcg_ia.api.app import app


client = TestClient(app)


def test_ai_providers_and_token_budget_endpoints() -> None:
    providers_resp = client.get("/api/v1/ai/providers")
    assert providers_resp.status_code == 200
    pdata = providers_resp.json()
    provider_ids = {p["provider_id"] for p in pdata["llm_providers"]}
    agent_ids = {a["connector_id"] for a in pdata["external_agents"]}

    assert {"gemini", "groq", "openai", "anthropic", "deepseek", "xai", "ollama"}.issubset(
        provider_ids
    )
    assert {"perplexity", "devin", "claude_code_mcp", "claude_cowork"}.issubset(agent_ids)

    budget_resp = client.get(
        "/api/v1/ai/token-budget",
        params={"mode": "tactical_hint", "expected_turns_per_duel": 10, "rounds_in_tournament": 5},
    )
    assert budget_resp.status_code == 200
    bdata = budget_resp.json()
    assert bdata["per_duel_estimate"]["expected_assisted_turns"] == 10
    assert bdata["per_tournament_estimate"]["rounds"] == 5


def test_live_duel_ai_assist_and_mcp_snapshot() -> None:
    create_resp = client.post("/api/v1/duels", json={"tcg_id": "magic"})
    assert create_resp.status_code in {200, 201}
    duel_data = create_resp.json()
    game_id = duel_data["game_id"]

    assist_resp = client.post(
        f"/api/v1/duels/{game_id}/ai/assist",
        json={"mode": "tactical_hint", "provider_override": "heuristic_local"},
    )
    assert assist_resp.status_code == 200
    advice = assist_resp.json()
    assert advice["game_id"] == game_id
    assert advice["tcg_id"] == "magic"
    assert advice["orb_state"] in {
        "tactical_suggestion",
        "danger_alert",
        "opponent_pattern_detected",
        "victory_analysis",
    }
    assert "recommended_move" in advice

    # Probar herramienta MCP `get_duel_tactical_snapshot` sobre el duelo recién creado
    mcp_resp = client.post(
        "/api/v1/ai/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 42,
            "method": "tools/call",
            "params": {
                "name": "get_duel_tactical_snapshot",
                "arguments": {"game_id": game_id},
            },
        },
    )
    assert mcp_resp.status_code == 200
    snapshot = mcp_resp.json()["result"]["structuredContent"]
    assert snapshot["digest"]["game_id"] == game_id


def test_match_learning_and_metrics_endpoints() -> None:
    learn_resp = client.post(
        "/api/v1/ai/learn/match",
        json={
            "player_key": "planeswalker_01",
            "opponent_key": "control_mage_99",
            "tcg_id": "magic",
            "won": True,
            "detected_playstyle": "midrange_value",
            "player_archetype": "Golgari Midrange",
            "opponent_archetype": "Azorius Control",
            "new_mistakes": ["atacar contra maná blanco abierto sin cebo"],
            "opponent_patterns": ["guarda Wandering Emperor en turno 4"],
        },
    )
    assert learn_resp.status_code == 200
    learned = learn_resp.json()
    assert learned["orb_state"] == "victory_analysis"
    assert learned["player_profile"]["matches_analyzed"] >= 1

    mem_resp = client.get(
        "/api/v1/ai/memory/magic/planeswalker_01",
        params={"opponent_key": "control_mage_99"},
    )
    assert mem_resp.status_code == 200
    assert mem_resp.json()["opponent_scouting"]["detected_archetype"] == "Azorius Control"

    metrics_resp = client.get("/api/v1/ai/metrics")
    assert metrics_resp.status_code == 200
    assert "total_tokens" in metrics_resp.json()