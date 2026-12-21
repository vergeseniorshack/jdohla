from __future__ import annotations

import json
import time
import urllib.request
from typing import Any, Callable

from pydantic import BaseModel, Field

from card_tcg_ia.ai.models import (
    AIProviderKind,
    AgentConnectorKind,
    AssistantMode,
    TokenUsageMetrics,
)
from card_tcg_ia.ai.providers import HttpTransport, _default_http_transport
from card_tcg_ia.config import AppSettings, get_settings

# ============================================================================
# GUÍA DE CONEXIÓN CON AGENTES EXTERNOS Y MCP
# ----------------------------------------------------------------------------
# - Claude Code (CLI) / Claude Cowork (Desktop):
#   Se conectan mediante el protocolo MCP (Model Context Protocol). Este módulo
#   expone `MCPAgentBridge.list_tools()` y `MCPAgentBridge.call_tool()` que luego
#   publicaremos por HTTP en `/api/v1/ai/mcp` para registrar Card TCG IA como
#   servidor MCP de herramientas tácticas.
#
# - Perplexity Sonar Agent:
#   Configura `AI_AGENT_CONNECTOR=perplexity` y `PERPLEXITY_API_KEY` para
#   enriquecer preparación de torneos con búsqueda de metajuego y banlists.
#
# - Devin AI Agent:
#   Configura `AI_AGENT_CONNECTOR=devin` y `DEVIN_API_KEY` para delegar tareas
#   asíncronas de simulación o auditoría sobre listas de mazos / repositorios.
#
# - OpenAI Responses Agent (Web Search / Tools):
#   Compatible configurando `AI_AGENT_CONNECTOR=openai_agent` + `OPENAI_API_KEY`.
# ============================================================================


class AgentExecutionResponse(BaseModel):
    """Respuesta unificada de un conector de agente externo o puente MCP."""

    connector: AgentConnectorKind
    status: str = "ok"
    summary: str
    citations: list[str] = Field(default_factory=list)
    session_url: str | None = None
    structured_data: dict[str, Any] = Field(default_factory=dict)
    telemetry: TokenUsageMetrics = Field(default_factory=TokenUsageMetrics)


class ExternalAgentHub:
    """Orquestador de conectores hacia Perplexity, Devin AI, OpenAI Agents y MCP."""

    def __init__(
        self,
        settings: AppSettings | None = None,
        transport: HttpTransport | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.transport = transport or _default_http_transport

    def resolve_connector(self, override: str | None = None) -> AgentConnectorKind:
        raw = (override or self.settings.ai_agent_connector or "none").strip().lower()
        try:
            return AgentConnectorKind(raw)
        except ValueError:
            return AgentConnectorKind.NONE

    def list_available_agents(self) -> list[dict[str, Any]]:
        active = self.resolve_connector()
        catalog = [
            {
                "connector_id": AgentConnectorKind.PERPLEXITY.value,
                "display_name": "Perplexity Sonar Meta-Research Agent",
                "configured": bool(self.settings.perplexity_api_key),
                "protocol": "rest_chat_citations",
                "env_key_name": "PERPLEXITY_API_KEY",
            },
            {
                "connector_id": AgentConnectorKind.DEVIN.value,
                "display_name": "Devin AI Autonomous Session Connector",
                "configured": bool(self.settings.devin_api_key),
                "protocol": "rest_sessions",
                "env_key_name": "DEVIN_API_KEY",
            },
            {
                "connector_id": AgentConnectorKind.CLAUDE_CODE_MCP.value,
                "display_name": "Claude Code (Model Context Protocol Bridge)",
                "configured": self.settings.mcp_server_enabled,
                "protocol": "mcp_jsonrpc",
                "env_key_name": "MCP_BRIDGE_TOKEN",
            },
            {
                "connector_id": AgentConnectorKind.CLAUDE_COWORK_MCP.value,
                "display_name": "Claude Cowork (Model Context Protocol Bridge)",
                "configured": self.settings.mcp_server_enabled,
                "protocol": "mcp_jsonrpc",
                "env_key_name": "MCP_BRIDGE_TOKEN",
            },
            {
                "connector_id": AgentConnectorKind.OPENAI_RESPONSES.value,
                "display_name": "OpenAI Responses Tool Agent",
                "configured": bool(self.settings.openai_api_key),
                "protocol": "rest_responses",
                "env_key_name": "OPENAI_API_KEY",
            },
        ]
        for item in catalog:
            item["is_active"] = item["connector_id"] == active.value
        return catalog

    def research_metagame(
        self,
        *,
        tcg_id: str,
        query: str,
        connector_override: str | None = None,
    ) -> AgentExecutionResponse:
        """Consulta de metajuego/banlists vía Perplexity (con modo offline si no hay API Key)."""
        connector = self.resolve_connector(connector_override or "perplexity")
        if not self.settings.perplexity_api_key:
            return AgentExecutionResponse(
                connector=connector,
                status="offline_preview",
                summary=(
                    f"[Modo local sin PERPLEXITY_API_KEY] Resumen base para {tcg_id}: "
                    f"prioriza consistencia de curva/recursos y revisa el catálogo sincronizado "
                    f"para '{query}'."
                ),
                telemetry=TokenUsageMetrics(
                    provider_id=AIProviderKind.HEURISTIC_LOCAL,
                    model_id="offline-meta-guide",
                    agent_connector=connector,
                    interaction_mode=AssistantMode.META_RESEARCH,
                    fallback_triggered=True,
                    fallback_reason="missing_api_key:PERPLEXITY_API_KEY",
                ),
            )

        started = time.perf_counter()
        url = f"{self.settings.perplexity_base_url.rstrip('/')}/chat/completions"
        body = {
            "model": self.settings.perplexity_model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        f"Eres un analista competitivo experto en {tcg_id}. "
                        "Responde con hallazgos concisos sobre metajuego, matchups y ajustes."
                    ),
                },
                {"role": "user", "content": query},
            ],
            "max_tokens": self.settings.ai_max_output_tokens,
            "temperature": 0.2,
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.settings.perplexity_api_key}",
            },
            method="POST",
        )
        data = self.transport(req, self.settings.ai_timeout_seconds)
        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)

        choices = data.get("choices") or []
        summary = ""
        if choices:
            summary = str((choices[0].get("message") or {}).get("content", ""))
        citations = [str(c) for c in (data.get("citations") or [])]
        usage = data.get("usage") or {}
        p_tok = int(usage.get("prompt_tokens", 0))
        c_tok = int(usage.get("completion_tokens", 0))

        return AgentExecutionResponse(
            connector=AgentConnectorKind.PERPLEXITY,
            status="ok",
            summary=summary,
            citations=citations,
            telemetry=TokenUsageMetrics(
                provider_id=AIProviderKind.HEURISTIC_LOCAL,
                model_id=self.settings.perplexity_model,
                agent_connector=AgentConnectorKind.PERPLEXITY,
                interaction_mode=AssistantMode.META_RESEARCH,
                prompt_tokens=p_tok,
                completion_tokens=c_tok,
                total_tokens=int(usage.get("total_tokens", p_tok + c_tok)),
                latency_ms=latency_ms,
            ),
        )

    def dispatch_devin_audit_session(
        self,
        *,
        tcg_id: str,
        task_prompt: str,
    ) -> AgentExecutionResponse:
        """Crea una sesión asíncrona en Devin AI API (o devuelve vista previa segura sin llave)."""
        if not self.settings.devin_api_key:
            return AgentExecutionResponse(
                connector=AgentConnectorKind.DEVIN,
                status="dry_run_no_key",
                summary=(
                    f"Sesión Devin AI preparada en modo vista previa para '{tcg_id}'. "
                    "Configura DEVIN_API_KEY en .env para despachar sesiones remotas."
                ),
                structured_data={"queued_prompt": task_prompt, "tcg_id": tcg_id},
                telemetry=TokenUsageMetrics(
                    agent_connector=AgentConnectorKind.DEVIN,
                    interaction_mode=AssistantMode.TOURNAMENT_PREP,
                    fallback_triggered=True,
                    fallback_reason="missing_api_key:DEVIN_API_KEY",
                ),
            )

        started = time.perf_counter()
        url = f"{self.settings.devin_base_url.rstrip('/')}/sessions"
        body = {"prompt": f"[Card TCG IA - {tcg_id}] {task_prompt}"}
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.settings.devin_api_key}",
            },
            method="POST",
        )
        data = self.transport(req, self.settings.ai_timeout_seconds)
        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        session_id = str(data.get("session_id", ""))
        session_url = data.get("url")

        return AgentExecutionResponse(
            connector=AgentConnectorKind.DEVIN,
            status="dispatched",
            summary=f"Sesión Devin iniciada ({session_id}).",
            session_url=str(session_url) if session_url else None,
            structured_data=data,
            telemetry=TokenUsageMetrics(
                model_id="devin-session-v1",
                agent_connector=AgentConnectorKind.DEVIN,
                interaction_mode=AssistantMode.TOURNAMENT_PREP,
                latency_ms=latency_ms,
            ),
        )


class MCPAgentBridge:
    """
    Puente compatible con Model Context Protocol (MCP) para que agentes externos
    como Claude Code, Claude Cowork, Cursor o Codex interactúen con Card TCG IA.
    """

    def __init__(self) -> None:
        self._handlers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {}

    def register_tool_handler(
        self,
        tool_name: str,
        handler: Callable[[dict[str, Any]], dict[str, Any]],
    ) -> None:
        self._handlers[tool_name] = handler

    def list_tools(self) -> list[dict[str, Any]]:
        """Esquema MCP `tools/list` consumible por Claude Code / Claude Cowork."""
        return [
            {
                "name": "get_duel_tactical_snapshot",
                "description": (
                    "Obtiene el estado resumido del duelo activo, recursos, zonas clave y "
                    "jugada heurística base para Magic, Yu-Gi-Oh! o Pokémon TCG."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {"game_id": {"type": "string"}},
                    "required": ["game_id"],
                },
            },
            {
                "name": "get_player_and_opponent_memory",
                "description": (
                    "Consulta lo aprendido sobre el jugador y el scouting acumulado del rival "
                    "en el TCG especificado."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "player_key": {"type": "string"},
                        "opponent_key": {"type": "string"},
                        "tcg_id": {"type": "string"},
                    },
                    "required": ["player_key", "tcg_id"],
                },
            },
            {
                "name": "calculate_assistant_token_budget",
                "description": (
                    "Calcula los tokens mínimos y recomendables por turno, partida y torneo."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "mode": {"type": "string"},
                        "expected_turns_per_duel": {"type": "integer"},
                        "rounds_in_tournament": {"type": "integer"},
                    },
                },
            },
        ]

    def handle_jsonrpc(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Procesa peticiones JSON-RPC 2.0 (`tools/list` y `tools/call`) de clientes MCP."""
        req_id = payload.get("id", 1)
        method = payload.get("method", "")

        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "serverInfo": {"name": "card-tcg-ia-mcp", "version": "0.2.0-alpha.1"},
                    "capabilities": {"tools": {}},
                },
            }

        if method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"tools": self.list_tools()},
            }

        if method == "tools/call":
            params = payload.get("params") or {}
            tool_name = str(params.get("name", ""))
            arguments = params.get("arguments") or {}
            handler = self._handlers.get(tool_name)
            if handler is None:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Tool '{tool_name}' no registrada."},
                }
            output = handler(arguments)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(output, ensure_ascii=False)}],
                    "structuredContent": output,
                },
            }

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Método MCP '{method}' no soportado."},
        }