# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from card_tcg_ia.api.infra.ai_security import (
    ALLOWED_MCP_TOOLS,
    AIQuotaTracker,
    execute_allowlisted_mcp_tool,
    sanitize_untrusted_prompt_text,
    verify_mcp_bridge_request,
)


class MCPToolInvokeRequest(BaseModel):
    tool_name: str = Field(min_length=2, max_length=64)
    arguments: dict[str, Any] = Field(default_factory=dict)
    agent_context_note: str = Field(default="", max_length=400)


def build_mcp_secure_router(
    *,
    session_loader: Callable[[str], dict[str, Any] | None],
    supported_tcgs_provider: Callable[[], list[str]],
    quota_tracker: AIQuotaTracker,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/ai/mcp", tags=["ai-mcp-bridge-security"])

    @router.get("/tools")
    def list_allowlisted_mcp_tools(
        _client_id: str = Depends(verify_mcp_bridge_request),
    ) -> dict[str, Any]:
        tools = [
            {"name": name, "description": meta["description"]}
            for name, meta in sorted(ALLOWED_MCP_TOOLS.items())
        ]
        return {"count": len(tools), "allowlisted_tools": tools}

    @router.post("/invoke")
    def invoke_allowlisted_mcp_tool(
        payload: MCPToolInvokeRequest,
        _client_id: str = Depends(verify_mcp_bridge_request),
    ) -> dict[str, Any]:
        sanitized_note = sanitize_untrusted_prompt_text(
            payload.agent_context_note,
            field_name="agent_context_note",
            max_len=400,
        )

        scope_game_id = str(payload.arguments.get("game_id") or "global_mcp").strip()
        quota = quota_tracker.check_and_consume(f"mcp:{scope_game_id}")

        result = execute_allowlisted_mcp_tool(
            tool_name=payload.tool_name,
            arguments=payload.arguments,
            session_loader=session_loader,
            supported_tcgs=supported_tcgs_provider(),
        )
        return {
            "tool_name": payload.tool_name,
            "result": result,
            "sanitized_note": sanitized_note["sanitized_text"],
            "prompt_injection_filtered": sanitized_note["flagged_injection"],
            "quota": quota,
        }

    return router