from __future__ import annotations

from typing import Any
import urllib.request

from card_tcg_ia.ai.agents import ExternalAgentHub, MCPAgentBridge
from card_tcg_ia.ai.models import AIProviderKind, AgentConnectorKind, AssistantMode, calculate_token_budget
from card_tcg_ia.ai.providers import MultiProviderLLMGateway
from card_tcg_ia.config import AppSettings


def test_gateway_falls_back_to_heuristic_when_api_key_is_missing() -> None:
    settings = AppSettings(ai_provider="gemini", gemini_api_key=None, ai_fallback_to_heuristic=True)
    gateway = MultiProviderLLMGateway(settings=settings)

    fallback = {"headline": "Jugada heurística segura", "action_type": "ATTACK"}
    result = gateway.generate_structured_advice(
        system_prompt="Coach TCG",
        user_prompt="Estado actual",
        fallback_payload=fallback,
    )

    assert result.parsed_json["headline"] == "Jugada heurística segura"
    assert result.telemetry.provider_id == AIProviderKind.HEURISTIC_LOCAL
    assert result.telemetry.fallback_triggered is True
    assert result.telemetry.fallback_reason == "missing_api_key:GEMINI_API_KEY"


def test_gemini_adapter_parses_json_and_token_telemetry() -> None:
    def fake_gemini_transport(req: urllib.request.Request, timeout: float) -> dict[str, Any]:
        assert "generativelanguage.googleapis.com" in req.full_url
        return {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": '```json\n{"headline": "Invoca y guarda respuesta", "risk_level": "low"}\n```'
                            }
                        ]
                    }
                }
            ],
            "usageMetadata": {
                "promptTokenCount": 420,
                "candidatesTokenCount": 135,
                "cachedContentTokenCount": 80,
                "thoughtsTokenCount": 45,
                "totalTokenCount": 600,
            },
        }

    settings = AppSettings(ai_provider="gemini", ai_model="gemini-2.5-flash", gemini_api_key="test-key")
    gateway = MultiProviderLLMGateway(settings=settings, transport=fake_gemini_transport)

    res = gateway.generate_structured_advice(
        system_prompt="System",
        user_prompt="Turn state",
        fallback_payload={},
    )

    assert res.parsed_json["headline"] == "Invoca y guarda respuesta"
    assert res.telemetry.provider_id == AIProviderKind.GEMINI
    assert res.telemetry.prompt_tokens == 420
    assert res.telemetry.completion_tokens == 135
    assert res.telemetry.cached_tokens == 80
    assert res.telemetry.reasoning_tokens == 45
    assert res.telemetry.total_tokens == 600


def test_openai_and_anthropic_adapters_parse_usage_and_cost() -> None:
    def fake_openai_transport(req: urllib.request.Request, timeout: float) -> dict[str, Any]:
        return {
            "choices": [{"message": {"content": '{"headline": "Reserva maná azul"}'}}],
            "usage": {
                "prompt_tokens": 500,
                "completion_tokens": 200,
                "total_tokens": 700,
                "prompt_tokens_details": {"cached_tokens": 100},
                "completion_tokens_details": {"reasoning_tokens": 50},
            },
        }

    oa_settings = AppSettings(ai_provider="openai", ai_model="gpt-4.1-mini", openai_api_key="sk-test")
    oa_gateway = MultiProviderLLMGateway(settings=oa_settings, transport=fake_openai_transport)
    oa_res = oa_gateway.generate_structured_advice(
        system_prompt="MTG Coach",
        user_prompt="2 islands open",
        fallback_payload={},
    )
    assert oa_res.telemetry.provider_id == AIProviderKind.OPENAI
    assert oa_res.telemetry.total_tokens == 700
    assert oa_res.telemetry.estimated_cost_usd > 0.0

    def fake_claude_transport(req: urllib.request.Request, timeout: float) -> dict[str, Any]:
        assert req.get_header("X-api-key") == "sk-ant-test"
        return {
            "content": [{"type": "text", "text": '{"headline": "Evoluciona en banca"}'}],
            "usage": {"input_tokens": 400, "output_tokens": 150, "cache_read_input_tokens": 50},
        }

    cl_settings = AppSettings(
        ai_provider="anthropic",
        ai_model="claude-3-7-sonnet-latest",
        anthropic_api_key="sk-ant-test",
    )
    cl_gateway = MultiProviderLLMGateway(settings=cl_settings, transport=fake_claude_transport)
    cl_res = cl_gateway.generate_structured_advice(
        system_prompt="PKM Coach",
        user_prompt="Bench state",
        fallback_payload={},
    )
    assert cl_res.telemetry.provider_id == AIProviderKind.ANTHROPIC
    assert cl_res.telemetry.total_tokens == 550
    assert cl_res.telemetry.cached_tokens == 50


def test_external_agents_and_mcp_bridge_jsonrpc() -> None:
    hub = ExternalAgentHub(settings=AppSettings(perplexity_api_key=None, devin_api_key=None))
    meta = hub.research_metagame(tcg_id="duel_monsters", query="Top handtraps actuales")
    assert meta.status == "offline_preview"
    assert meta.connector == AgentConnectorKind.PERPLEXITY

    devin = hub.dispatch_devin_audit_session(tcg_id="magic", task_prompt="Auditar curva Commander")
    assert devin.status == "dry_run_no_key"
    assert devin.connector == AgentConnectorKind.DEVIN

    mcp = MCPAgentBridge()
    mcp.register_tool_handler(
        "calculate_assistant_token_budget",
        lambda args: calculate_token_budget(
            mode=AssistantMode(args.get("mode", "tactical_hint")),
            expected_turns_per_duel=int(args.get("expected_turns_per_duel", 6)),
        ),
    )

    tools_resp = mcp.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert len(tools_resp["result"]["tools"]) == 3

    call_resp = mcp.handle_jsonrpc(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "calculate_assistant_token_budget",
                "arguments": {"mode": "tactical_hint", "expected_turns_per_duel": 6},
            },
        }
    )
    assert call_resp["result"]["structuredContent"]["mode"] == "tactical_hint"