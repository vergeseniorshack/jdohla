# free signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from typing import Any

from card_tcg_ia.ai.agents import AgentExecutionResponse, ExternalAgentHub, MCPAgentBridge
from card_tcg_ia.ai.memory import CoachMemoryStore
from card_tcg_ia.ai.models import (
    AIProviderKind,
    AssistantAdviceResponse,
    AssistantMode,
    DEFAULT_TOKEN_BUDGETS,
    OpponentScoutingReport,
    OrbVisualState,
    PlayerLearningProfile,
    RiskLevel,
    TacticalMoveOption,
    TokenUsageMetrics,
    TournamentRoundInsight,
    calculate_token_budget,
)
from card_tcg_ia.ai.providers import LLMGenerationResult, MultiProviderLLMGateway
from card_tcg_ia.ai.strategist import HeuristicStrategist
from card_tcg_ia.ai.tcg_prompts import (
    build_compact_board_digest,
    build_system_prompt,
    build_user_prompt,
    compute_board_state_hash,
)
from card_tcg_ia.config import AppSettings, get_settings
from card_tcg_ia.core.chains import summarize_board_chain_risks
from card_tcg_ia.core.fog_of_war import apply_fog_of_war
from card_tcg_ia.core.models import GameState


def _normalize_heuristic_move(raw_suggestion: Any) -> dict[str, Any]:
    """Adapta cualquier salida de `HeuristicStrategist` a un diccionario uniforme."""
    if raw_suggestion is None:
        return {
            "action_type": "EVALUATE_BOARD",
            "card_id": None,
            "card_name": None,
            "rationale": "Mantener control de recursos y avanzar a la siguiente fase segura.",
        }
    if isinstance(raw_suggestion, dict):
        return {
            "action_type": str(
                raw_suggestion.get("action_type")
                or raw_suggestion.get("action")
                or raw_suggestion.get("move")
                or "TACTICAL_PLAY"
            ),
            "card_id": raw_suggestion.get("card_id"),
            "card_name": raw_suggestion.get("card_name") or raw_suggestion.get("card"),
            "rationale": str(
                raw_suggestion.get("rationale")
                or raw_suggestion.get("reason")
                or raw_suggestion.get("description")
                or "Jugada sugerida por el motor heurístico del TCG."
            ),
        }
    if isinstance(raw_suggestion, list) and raw_suggestion:
        return _normalize_heuristic_move(raw_suggestion[0])
    if hasattr(raw_suggestion, "model_dump"):
        return _normalize_heuristic_move(raw_suggestion.model_dump())
    return {
        "action_type": str(getattr(raw_suggestion, "action_type", "TACTICAL_PLAY")),
        "card_id": getattr(raw_suggestion, "card_id", None),
        "card_name": getattr(raw_suggestion, "card_name", None),
        "rationale": str(getattr(raw_suggestion, "rationale", raw_suggestion)),
    }


def _resolve_risk_level(raw_value: Any, board_digest: dict[str, Any], viewer_id: str) -> RiskLevel:
    if isinstance(raw_value, str):
        lowered = raw_value.strip().lower()
        for candidate in RiskLevel:
            if candidate.value == lowered:
                return candidate

    p_info = (board_digest.get("players") or {}).get(viewer_id) or {}
    lp = p_info.get("life_points")
    tcg_id = str(board_digest.get("tcg_id", ""))
    if isinstance(lp, (int, float)):
        if (tcg_id == "duel_monsters" and lp <= 2000) or (tcg_id == "magic" and lp <= 5):
            return RiskLevel.HIGH
    return RiskLevel.LOW


def _determine_orb_state(mode: AssistantMode, risk: RiskLevel) -> OrbVisualState:
    if mode in {AssistantMode.POST_MATCH_COACH, AssistantMode.TOURNAMENT_PREP}:
        return OrbVisualState.VICTORY_ANALYSIS
    if risk in {RiskLevel.HIGH, RiskLevel.CRITICAL}:
        return OrbVisualState.DANGER_ALERT
    if mode == AssistantMode.OPPONENT_READ:
        return OrbVisualState.OPPONENT_PATTERN_DETECTED
    return OrbVisualState.TACTICAL_SUGGESTION


def _resolve_gateway_transport(gateway: MultiProviderLLMGateway) -> Any | None:
    for attr_name in ("transport", "_transport", "_http_transport"):
        candidate = getattr(gateway, attr_name, None)
        if callable(candidate):
            return candidate
    for attr_name, attr_val in vars(gateway).items():
        if "transport" in attr_name and callable(attr_val):
            return attr_val
    return None


class TacticalCopilotEngine:
    """
    Asistente Táctico Multi-TCG que acompaña al jugador durante duelos y torneos:
    combina validación heurística, memoria evolutiva (jugador/rival/torneo),
    guardrails de cuota/cooldown, Gateway Multi-LLM, Agentes Externos y puente MCP.
    """

    def __init__(
        self,
        *,
        settings: AppSettings | None = None,
        gateway: MultiProviderLLMGateway | None = None,
        agent_hub: ExternalAgentHub | None = None,
        memory: CoachMemoryStore | None = None,
        strategist: HeuristicStrategist | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.gateway = gateway or MultiProviderLLMGateway(settings=self.settings)
        self.agent_hub = agent_hub or ExternalAgentHub(settings=self.settings)
        self.memory = memory or CoachMemoryStore(settings=self.settings)
        self.strategist = strategist or HeuristicStrategist()
        self.mcp_bridge = MCPAgentBridge()
        self._wire_default_mcp_tools()

    def _wire_default_mcp_tools(self) -> None:
        self.mcp_bridge.register_tool_handler(
            "get_player_and_opponent_memory",
            lambda args: {
                "player_profile": self.memory.get_player_profile(
                    str(args.get("player_key", "player_1")),
                    str(args.get("tcg_id", "duel_monsters")),
                ).model_dump(),
                "opponent_scouting": self.memory.get_opponent_scouting(
                    str(args.get("player_key", "player_1")),
                    str(args.get("opponent_key", "rival_1")),
                    str(args.get("tcg_id", "duel_monsters")),
                ).model_dump(),
            },
        )
        self.mcp_bridge.register_tool_handler(
            "calculate_assistant_token_budget",
            lambda args: calculate_token_budget(
                mode=AssistantMode(str(args.get("mode", "tactical_hint"))),
                expected_turns_per_duel=int(args.get("expected_turns_per_duel", 8)),
                rounds_in_tournament=int(args.get("rounds_in_tournament", 4)),
            ),
        )

    def _extract_heuristic_baseline(self, state: Any, player_id: str) -> dict[str, Any]:
        for method_name in ("suggest_move", "recommend_move", "propose_action", "analyze"):
            fn = getattr(self.strategist, method_name, None)
            if callable(fn):
                try:
                    return _normalize_heuristic_move(fn(state, player_id))
                except TypeError:
                    try:
                        return _normalize_heuristic_move(fn(state))
                    except Exception:
                        continue
                except Exception:
                    continue
        return _normalize_heuristic_move(None)

    def _guardrail_fallback_result(
        self,
        fallback_payload: dict[str, Any],
        *,
        mode: AssistantMode,
        reason: str,
    ) -> LLMGenerationResult:
        return LLMGenerationResult(
            raw_text="",
            parsed_json=fallback_payload,
            telemetry=TokenUsageMetrics(
                provider_id=AIProviderKind.HEURISTIC_LOCAL,
                model_id="heuristic-v1",
                interaction_mode=mode,
                prompt_tokens=0,
                completion_tokens=0,
                total_tokens=0,
                estimated_cost_usd=0.0,
                latency_ms=0.1,
                fallback_triggered=True,
                fallback_reason=reason,
            ),
        )

    def advise_on_state(
        self,
        state: Any,
        *,
        player_key: str | None = None,
        opponent_key: str | None = None,
        mode: AssistantMode = AssistantMode.TACTICAL_HINT,
        recent_events: list[str] | None = None,
        extra_question: str | None = None,
        provider_override: str | None = None,
        model_override: str | None = None,
        user_api_key: str | None = None,
        bypass_cache: bool = False,
    ) -> AssistantAdviceResponse:
        """Genera recomendación táctica por jugador con Niebla de Guerra, análisis de cadenas y BYOK."""
        tcg_id = str(getattr(state, "tcg_id", "generic")).lower()
        game_id = str(getattr(state, "game_id", "local-duel"))
        active_pid = str(getattr(state, "active_player_id", "player_1"))
        p_key = player_key or active_pid

        # 0. Aplicar Niebla de Guerra estricta desde el asiento del jugador consultante
        visible_state = (
            apply_fog_of_war(state, p_key) if isinstance(state, GameState) else state
        )

        detected_opp = opponent_key
        if not detected_opp:
            players_obj = getattr(visible_state, "players", {})
            if isinstance(players_obj, dict):
                others = [str(k) for k in players_obj.keys() if str(k) != p_key]
                detected_opp = others[0] if others else "opponent_1"
            else:
                detected_opp = "opponent_1"

        # Seleccionar gateway (global o efímero con la API Key personal BYOK del jugador)
        active_gateway = self.gateway
        target_provider = active_gateway.resolve_provider_kind(provider_override)
        if user_api_key and target_provider != AIProviderKind.HEURISTIC_LOCAL:
            key_field = f"{target_provider.value}_api_key"
            if hasattr(self.settings, key_field):
                scoped_settings = self.settings.model_copy(update={key_field: user_api_key})
                active_gateway = MultiProviderLLMGateway(
                    settings=scoped_settings,
                    transport=_resolve_gateway_transport(self.gateway),
                )

        board_digest = build_compact_board_digest(visible_state, perspective_player_id=p_key)
        if isinstance(visible_state, GameState):
            board_digest["chain_analysis"] = summarize_board_chain_risks(visible_state, p_key)

        state_hash = compute_board_state_hash(board_digest, mode)
        byok_tag = "byok" if user_api_key else "srv"
        cache_key = f"{tcg_id}:{p_key}:{target_provider.value}:{byok_tag}:{state_hash}"

        # 1. Si el tablero visible exacto ya está en caché para este jugador, retornar sin gastar cuota
        if not bypass_cache and not extra_question:
            cached = self.memory.get_cached_advice(cache_key)
            if cached:
                return AssistantAdviceResponse.model_validate(cached)

        player_profile = self.memory.get_player_profile(p_key, tcg_id)
        scouting_report = self.memory.get_opponent_scouting(p_key, detected_opp, tcg_id)
        baseline = self._extract_heuristic_baseline(visible_state, p_key)
        chain_note = (board_digest.get("chain_analysis") or {}).get("tactical_chain_note", "")

        risk_fallback = _resolve_risk_level(None, board_digest, p_key)
        fallback_payload: dict[str, Any] = {
            "headline": f"[{tcg_id.upper()}] {baseline['action_type']} recomendado",
            "action_type": baseline["action_type"],
            "card_id": baseline.get("card_id"),
            "card_name": baseline.get("card_name"),
            "rationale": baseline["rationale"],
            "expected_impact": (
                f"Mantiene ventaja de tempo respetando reglas del turno actual. {chain_note}".strip()
            ),
            "risk_level": risk_fallback.value,
            "opponent_read": (
                f"Arquetipo rival estimado: {scouting_report.detected_archetype} "
                f"(agresión {scouting_report.aggression_score:.2f}). {chain_note}".strip()
            ),
            "learning_note": (
                f"Recuerda cuidar: {player_profile.recurring_mistakes[0]}"
                if player_profile.recurring_mistakes
                else "Sigue consolidando tu curva de recursos en los primeros turnos."
            ),
            "win_probability_estimate": 0.52,
            "narration_line": "¡El pulso del duelo cambia: ejecuta tu jugada con precisión!",
        }

        # 2. Cuota independiente si es duelo sin asiento explícito o con asiento autenticado
        quota_key = game_id if player_key is None else f"{game_id}:{p_key}"
        cooldown_scope = f"{game_id}:{p_key}:{mode.value}"
        max_calls = max(1, int(self.settings.ai_max_calls_per_duel))
        cooldown_sec = max(0, int(self.settings.ai_cooldown_seconds))

        if target_provider != AIProviderKind.HEURISTIC_LOCAL:
            used_calls = self.memory.get_duel_llm_call_count(quota_key)
            if used_calls >= max_calls:
                llm_res = self._guardrail_fallback_result(
                    fallback_payload,
                    mode=mode,
                    reason=f"max_calls_per_duel_exceeded:{max_calls}",
                )
            elif not bypass_cache and cooldown_sec > 0 and self.memory.is_in_cooldown(cooldown_scope):
                llm_res = self._guardrail_fallback_result(
                    fallback_payload,
                    mode=mode,
                    reason=f"cooldown_active:{cooldown_sec}s",
                )
            else:
                budget = DEFAULT_TOKEN_BUDGETS[mode]
                sliced_events = (recent_events or [])[-budget.max_recent_events :]
                enriched_question = (
                    f"{extra_question or ''}\nContexto de Cadena/Pila: {chain_note}".strip()
                    if chain_note
                    else extra_question
                )
                system_prompt = build_system_prompt(tcg_id, mode)
                user_prompt = build_user_prompt(
                    board_digest=board_digest,
                    heuristic_baseline=baseline,
                    player_profile=player_profile,
                    opponent_scouting=scouting_report,
                    recent_events=sliced_events,
                    extra_question=enriched_question or None,
                )
                llm_res = active_gateway.generate_structured_advice(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    fallback_payload=fallback_payload,
                    mode=mode,
                    provider_override=provider_override,
                    model_override=model_override,
                )
                if not llm_res.telemetry.fallback_triggered:
                    self.memory.increment_duel_llm_call_count(quota_key)
                    if quota_key != game_id:
                        self.memory.increment_duel_llm_call_count(game_id)
                    self.memory.mark_cooldown(cooldown_scope, cooldown_sec)
        else:
            llm_res = active_gateway.generate_structured_advice(
                system_prompt="",
                user_prompt="",
                fallback_payload=fallback_payload,
                mode=mode,
                provider_override=AIProviderKind.HEURISTIC_LOCAL.value,
            )

        data = {**fallback_payload, **llm_res.parsed_json}
        risk = _resolve_risk_level(data.get("risk_level"), board_digest, p_key)
        orb_state = _determine_orb_state(mode, risk)

        try:
            win_prob = float(data.get("win_probability_estimate", 0.50))
            win_prob = max(0.0, min(1.0, win_prob))
        except (TypeError, ValueError):
            win_prob = 0.50

        advice = AssistantAdviceResponse(
            game_id=game_id,
            tcg_id=tcg_id,
            mode=mode,
            orb_state=orb_state,
            headline=str(data.get("headline", fallback_payload["headline"])),
            recommended_move=TacticalMoveOption(
                action_type=str(data.get("action_type", baseline["action_type"])),
                card_id=data.get("card_id") or baseline.get("card_id"),
                card_name=data.get("card_name") or baseline.get("card_name"),
                rationale=str(data.get("rationale", baseline["rationale"])),
                expected_impact=str(data.get("expected_impact", "")),
            ),
            risk_level=risk,
            opponent_read=str(data.get("opponent_read", "")),
            learning_note=str(data.get("learning_note", "")),
            win_probability_estimate=win_prob,
            narration_line=str(data.get("narration_line", "")),
            telemetry=llm_res.telemetry,
        )

        player_profile.suggestions_offered += 1
        self.memory.upsert_player_profile(player_profile)
        self.memory.record_telemetry(
            game_id=game_id,
            tcg_id=tcg_id,
            metrics=llm_res.telemetry,
            orb_state=orb_state,
        )
        if not (
            llm_res.telemetry.fallback_reason
            and llm_res.telemetry.fallback_reason.startswith("cooldown_active:")
        ):
            self.memory.set_cached_advice(
                cache_key,
                advice.model_dump(mode="json"),
                ttl_seconds=max(10, cooldown_sec * 10),
            )
        return advice

    def complete_match_and_learn(
        self,
        *,
        player_key: str,
        opponent_key: str,
        tcg_id: str,
        won: bool,
        is_draw: bool = False,
        detected_playstyle: str | None = None,
        player_archetype: str | None = None,
        opponent_archetype: str | None = None,
        new_mistakes: list[str] | None = None,
        new_strengths: list[str] | None = None,
        opponent_patterns: list[str] | None = None,
        opponent_threats: list[str] | None = None,
        followed_suggestions_delta: int = 0,
    ) -> tuple[PlayerLearningProfile, OpponentScoutingReport]:
        """Registra el resultado de una partida (victoria, derrota o empate) con precisión exacta."""
        outcome_label = "Empate" if is_draw else ("Victoria" if won else "Derrota")
        memo = f"Último duelo en {tcg_id}: {outcome_label} vs {opponent_key}."
        return self.memory.record_match_learning(
            player_key=player_key,
            opponent_key=opponent_key,
            tcg_id=tcg_id.lower(),
            won=won,
            is_draw=is_draw,
            detected_playstyle=detected_playstyle,
            player_archetype=player_archetype,
            opponent_archetype=opponent_archetype,
            new_mistakes=new_mistakes,
            new_strengths=new_strengths,
            opponent_patterns=opponent_patterns,
            opponent_threats=opponent_threats,
            followed_suggestions_delta=followed_suggestions_delta,
            summary_memo=memo,
        )

    def record_tournament_round(
        self,
        insight: TournamentRoundInsight,
    ) -> TournamentRoundInsight:
        return self.memory.record_tournament_insight(insight)

    def consult_external_meta_agent(
        self,
        *,
        tcg_id: str,
        query: str,
        connector_override: str | None = None,
    ) -> AgentExecutionResponse:
        res = self.agent_hub.research_metagame(
            tcg_id=tcg_id,
            query=query,
            connector_override=connector_override,
        )
        self.memory.record_telemetry(
            game_id=None,
            tcg_id=tcg_id,
            metrics=res.telemetry,
            orb_state=OrbVisualState.THINKING,
        )
        return res