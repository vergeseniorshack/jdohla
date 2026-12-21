# free signals: https://194-242-56-10.sslip.io/m/gh
﻿from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from card_tcg_ia.ai.agents import AgentExecutionResponse
from card_tcg_ia.ai.assist_context import build_assist_payload
from card_tcg_ia.ai.copilot import TacticalCopilotEngine
from card_tcg_ia.ai.models import (
    AssistantAdviceResponse,
    AssistantMode,
    TournamentRoundInsight,
    calculate_token_budget,
)
from card_tcg_ia.ai.tcg_prompts import build_compact_board_digest


def _serialize_narration_items(lines: list[Any]) -> list[Any]:
    out: list[Any] = []
    for item in lines:
        if hasattr(item, "model_dump"):
            out.append(item.model_dump(mode="json"))
        else:
            out.append(item)
    return out


class AssistDuelRequest(BaseModel):
    player_key: str | None = None
    opponent_key: str | None = None
    mode: AssistantMode = AssistantMode.TACTICAL_HINT
    extra_question: str | None = None
    provider_override: str | None = None
    model_override: str | None = None
    bypass_cache: bool = False


class MatchLearningRequest(BaseModel):
    player_key: str
    opponent_key: str
    tcg_id: str = "duel_monsters"
    won: bool = False
    is_draw: bool = False
    detected_playstyle: str | None = None
    player_archetype: str | None = None
    opponent_archetype: str | None = None
    new_mistakes: list[str] = Field(default_factory=list)
    new_strengths: list[str] = Field(default_factory=list)
    opponent_patterns: list[str] = Field(default_factory=list)
    opponent_threats: list[str] = Field(default_factory=list)
    followed_suggestions_delta: int = 0


class MetaResearchRequest(BaseModel):
    tcg_id: str = "duel_monsters"
    query: str
    connector_override: str | None = None


class DevinAuditRequest(BaseModel):
    tcg_id: str = "magic"
    task_prompt: str


def build_ai_router(
    *,
    session_resolver: Callable[[str], tuple[Any, list[str]] | None],
    copilot: TacticalCopilotEngine | None = None,
) -> APIRouter:
    """
    Construye el router `/api/v1/ai` enlazado al almacén de sesiones activas de FastAPI.
    `session_resolver(game_id)` devuelve `(game_state, narration_lines)` o `None`.
    """
    engine = copilot or TacticalCopilotEngine()
    router = APIRouter(tags=["AI Tactical Assistant & Multi-Agent Gateway"])

    def _mcp_duel_snapshot(args: dict[str, Any]) -> dict[str, Any]:
        gid = str(args.get("game_id", ""))
        resolved = session_resolver(gid)
        if resolved is None:
            return {"error": f"Duel session '{gid}' not found."}
        state, narration = resolved
        tcg_id = str(getattr(state, "tcg_id", "duel_monsters"))
        directive = build_assist_payload(
            tcg_id=tcg_id,
            format_id=getattr(state, "format_id", None),
            provider_name=str(engine.settings.ai_provider),
            user_question="",
        )
        return {
            "digest": build_compact_board_digest(state),
            "ruleset_version": directive["ruleset_version"],
            "format_id": directive["format_id"],
            "recent_narration": _serialize_narration_items(narration[-8:]),
            "heuristic_baseline": engine._extract_heuristic_baseline(
                state, str(getattr(state, "active_player_id", "player_1"))
            ),
        }

    engine.mcp_bridge.register_tool_handler("get_duel_tactical_snapshot", _mcp_duel_snapshot)

    @router.get("/api/v1/ai/providers")
    def list_ai_providers_and_agents() -> dict[str, Any]:
        """Lista todos los proveedores LLM y conectores de Agentes / MCP disponibles."""
        return {
            "active_provider": engine.settings.ai_provider,
            "active_model": engine.settings.ai_model,
            "active_agent_connector": engine.settings.ai_agent_connector,
            "fallback_to_heuristic": engine.settings.ai_fallback_to_heuristic,
            "guardrails": {
                "cooldown_seconds": engine.settings.ai_cooldown_seconds,
                "max_calls_per_duel": engine.settings.ai_max_calls_per_duel,
                "max_output_tokens": engine.settings.ai_max_output_tokens,
            },
            "llm_providers": engine.gateway.list_available_providers(),
            "external_agents": engine.agent_hub.list_available_agents(),
        }

    @router.get("/api/v1/ai/token-budget")
    def get_ai_token_budget(
        mode: AssistantMode = Query(default=AssistantMode.TACTICAL_HINT),
        expected_turns_per_duel: int = Query(default=8, ge=1, le=60),
        rounds_in_tournament: int = Query(default=4, ge=1, le=20),
    ) -> dict[str, Any]:
        """Calcula presupuestos mínimos y recomendables de tokens por turno, duelo y torneo."""
        return calculate_token_budget(
            mode=mode,
            expected_turns_per_duel=expected_turns_per_duel,
            rounds_in_tournament=rounds_in_tournament,
        )

    @router.get("/api/v1/ai/metrics")
    def get_ai_telemetry_metrics() -> dict[str, Any]:
        """Devuelve el consumo acumulado de tokens, costos estimados, latencia y fallbacks."""
        return engine.memory.get_telemetry_summary()

    @router.get("/api/v1/duels/{game_id}/ai/quota")
    def get_duel_ai_quota_status(game_id: str) -> dict[str, Any]:
        """Consulta cuántas llamadas externas al LLM se han usado en un duelo frente al límite."""
        used = engine.memory.get_duel_llm_call_count(game_id)
        limit = max(1, int(engine.settings.ai_max_calls_per_duel))
        return {
            "game_id": game_id,
            "llm_calls_used": used,
            "max_calls_per_duel": limit,
            "remaining_llm_calls": max(0, limit - used),
            "cooldown_seconds": engine.settings.ai_cooldown_seconds,
        }

    @router.post(
        "/api/v1/duels/{game_id}/ai/assist",
        response_model=AssistantAdviceResponse,
    )
    def assist_active_duel(
        game_id: str,
        req: AssistDuelRequest,
    ) -> AssistantAdviceResponse:
        """
        Ejecuta el Copiloto Táctico sobre un duelo activo, devolviendo jugada recomendada,
        lectura del rival, nota de aprendizaje, estado de la esfera 3D (`orb_state`) y tokens.
        """
        resolved = session_resolver(game_id)
        if resolved is None:
            raise HTTPException(status_code=404, detail=f"Duel '{game_id}' not found.")
        state, narration_lines = resolved
        tcg_id = str(getattr(state, "tcg_id", "duel_monsters"))
        provider_name = str(req.provider_override or engine.settings.ai_provider)
        assist_ctx = build_assist_payload(
            tcg_id=tcg_id,
            format_id=getattr(state, "format_id", None),
            provider_name=provider_name,
            user_question=req.extra_question or "",
        )
        event_texts = [
            f"[RULESET={assist_ctx['ruleset_version']} FORMAT={assist_ctx['format_id']}]",
            *[
                getattr(line, "body", None) or getattr(line, "headline", None) or str(line)
                for line in narration_lines
            ],
        ]
        return engine.advise_on_state(
            state,
            player_key=req.player_key,
            opponent_key=req.opponent_key,
            mode=req.mode,
            recent_events=event_texts,
            extra_question=req.extra_question,
            provider_override=req.provider_override,
            model_override=req.model_override,
            bypass_cache=req.bypass_cache,
        )

    @router.get("/api/v1/ai/memory/{tcg_id}/{player_key}")
    def get_player_and_rival_memory(
        tcg_id: str,
        player_key: str,
        opponent_key: str | None = Query(default=None),
    ) -> dict[str, Any]:
        """Consulta el perfil evolutivo del jugador y opcionalmente el scouting de un rival."""
        profile = engine.memory.get_player_profile(player_key, tcg_id.lower())
        payload: dict[str, Any] = {
            "player_profile": profile.model_dump(),
            "losses_count": profile.losses_count,
            "alignment_rate_pct": profile.alignment_rate,
        }
        if opponent_key:
            scouting = engine.memory.get_opponent_scouting(
                player_key, opponent_key, tcg_id.lower()
            )
            payload["opponent_scouting"] = scouting.model_dump()
        return payload

    @router.post("/api/v1/ai/learn/match")
    def record_match_learning_endpoint(req: MatchLearningRequest) -> dict[str, Any]:
        """Actualiza la memoria del jugador y del rival al finalizar una partida."""
        profile, scouting = engine.complete_match_and_learn(
            player_key=req.player_key,
            opponent_key=req.opponent_key,
            tcg_id=req.tcg_id,
            won=req.won,
            is_draw=req.is_draw,
            detected_playstyle=req.detected_playstyle,
            player_archetype=req.player_archetype,
            opponent_archetype=req.opponent_archetype,
            new_mistakes=req.new_mistakes,
            new_strengths=req.new_strengths,
            opponent_patterns=req.opponent_patterns,
            opponent_threats=req.opponent_threats,
            followed_suggestions_delta=req.followed_suggestions_delta,
        )
        return {
            "status": "learned",
            "orb_state": "victory_analysis",
            "player_profile": profile.model_dump(),
            "opponent_scouting": scouting.model_dump(),
        }

    @router.post("/api/v1/ai/learn/tournament", response_model=TournamentRoundInsight)
    def record_tournament_round_endpoint(
        insight: TournamentRoundInsight,
    ) -> TournamentRoundInsight:
        """Guarda aprendizajes y recomendaciones de sideboard de una ronda de torneo."""
        return engine.record_tournament_round(insight)

    @router.get("/api/v1/ai/tournaments/{tournament_key}/insights")
    def list_tournament_insights_endpoint(
        tournament_key: str,
        player_key: str | None = Query(default=None),
    ) -> dict[str, Any]:
        rounds = engine.memory.list_tournament_insights(tournament_key, player_key=player_key)
        return {
            "tournament_key": tournament_key,
            "rounds_count": len(rounds),
            "insights": [r.model_dump() for r in rounds],
        }

    @router.post(
        "/api/v1/ai/agents/meta-research",
        response_model=AgentExecutionResponse,
    )
    def run_meta_research_agent(req: MetaResearchRequest) -> AgentExecutionResponse:
        """Invoca al conector de investigación de metajuego (Perplexity Sonar o modo local)."""
        return engine.consult_external_meta_agent(
            tcg_id=req.tcg_id,
            query=req.query,
            connector_override=req.connector_override,
        )

    @router.post(
        "/api/v1/ai/agents/devin-audit",
        response_model=AgentExecutionResponse,
    )
    def run_devin_audit_agent(req: DevinAuditRequest) -> AgentExecutionResponse:
        """Despacha o previsualiza una sesión asíncrona de auditoría en Devin AI."""
        return engine.agent_hub.dispatch_devin_audit_session(
            tcg_id=req.tcg_id,
            task_prompt=req.task_prompt,
        )

    @router.post("/api/v1/ai/mcp")
    def handle_mcp_jsonrpc_endpoint(payload: dict[str, Any]) -> dict[str, Any]:
        """
        Endpoint JSON-RPC 2.0 compatible con Model Context Protocol (MCP)
        para conectar Claude Code, Claude Cowork, Cursor o Codex.
        """
        if not engine.settings.mcp_server_enabled:
            raise HTTPException(status_code=403, detail="MCP bridge is disabled in settings.")
        return engine.mcp_bridge.handle_jsonrpc(payload)

    return router
