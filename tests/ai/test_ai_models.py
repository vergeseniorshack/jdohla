# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from card_tcg_ia.ai.models import (
    AIProviderKind,
    AgentConnectorKind,
    AssistantAdviceResponse,
    AssistantMode,
    OpponentScoutingReport,
    OrbVisualState,
    PlayerLearningProfile,
    RiskLevel,
    TacticalMoveOption,
    TokenUsageMetrics,
    calculate_token_budget,
)


def test_calculate_token_budget_returns_min_and_recommended_ranges() -> None:
    report = calculate_token_budget(
        mode=AssistantMode.TACTICAL_HINT,
        expected_turns_per_duel=8,
        rounds_in_tournament=4,
    )

    assert report["mode"] == "tactical_hint"
    assert report["per_call"]["minimum_tokens"] < report["per_call"]["recommended_tokens"]
    assert report["per_duel_estimate"]["minimum_total_tokens"] > report["per_call"]["minimum_tokens"]
    assert (
        report["per_tournament_estimate"]["recommended_total_tokens"]
        > report["per_duel_estimate"]["recommended_total_tokens"]
    )


def test_player_and_opponent_profiles_generate_compact_prompts() -> None:
    player = PlayerLearningProfile(
        player_key="kaiba_01",
        tcg_id="duel_monsters",
        playstyle="aggressive_combo",
        matches_analyzed=12,
        suggestions_offered=20,
        suggestions_followed=15,
        recurring_mistakes=["gastar negación en cebos", "extender sin respaldo ante Nibiru"],
        tactical_strengths=["cálculo de letal exacto"],
        win_rate=66.7,
    )
    opponent = OpponentScoutingReport(
        player_key="kaiba_01",
        opponent_key="yugi_01",
        tcg_id="duel_monsters",
        encounters=5,
        wins_against=2,
        losses_against=3,
        detected_archetype="control_spellcaster",
        aggression_score=0.35,
        observed_patterns=["deja 2 cartas colocadas en Main 2"],
        key_threat_cards=["Mirror Force", "Dark Magician"],
    )

    assert player.alignment_rate == 75.0
    player_line = player.to_compact_prompt_line()
    opponent_line = opponent.to_compact_prompt_line()

    assert "AfinidadIA=75.0%" in player_line
    assert "gastar negación en cebos" in player_line
    assert "control_spellcaster" in opponent_line
    assert "Mirror Force" in opponent_line


def test_assistant_advice_response_holds_orb_state_and_telemetry() -> None:
    advice = AssistantAdviceResponse(
        game_id="magic-1234abcd",
        tcg_id="magic",
        mode=AssistantMode.OPPONENT_READ,
        orb_state=OrbVisualState.DANGER_ALERT,
        headline="Cuidado: el rival dejó 2 islas enderezadas",
        recommended_move=TacticalMoveOption(
            action_type="PLAY_BAIT_SPELL",
            card_id="mtg_shock_01",
            card_name="Shock",
            rationale="Forzar contrahechizo antes de bajar tu amenaza principal.",
        ),
        risk_level=RiskLevel.HIGH,
        opponent_read="Probable Counterspell en mano.",
        telemetry=TokenUsageMetrics(
            provider_id=AIProviderKind.GEMINI,
            model_id="gemini-2.5-flash",
            agent_connector=AgentConnectorKind.PERPLEXITY,
            prompt_tokens=480,
            completion_tokens=190,
            total_tokens=670,
        ),
    )

    assert advice.orb_state == OrbVisualState.DANGER_ALERT
    assert advice.telemetry.provider_id == AIProviderKind.GEMINI
    assert advice.telemetry.agent_connector == AgentConnectorKind.PERPLEXITY
    assert advice.telemetry.total_tokens == 670