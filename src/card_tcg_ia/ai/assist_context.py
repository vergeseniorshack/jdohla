# free signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from typing import Literal, cast

from card_tcg_ia.ai.tcg_ruleset_context import SupportedTcgId, TcgPromptContextBuilder

RULESET_BUILDER = TcgPromptContextBuilder()

_TCG_ALIASES: dict[str, SupportedTcgId] = {
    "duel_monsters": "duel_monsters",
    "ygo": "duel_monsters",
    "yu-gi-oh": "duel_monsters",
    "pokemon": "pokemon",
    "pkm": "pokemon",
    "magic": "magic",
    "mtg": "magic",
}


def normalize_tcg_id(tcg_id: str | None) -> SupportedTcgId:
    cleaned = (tcg_id or "duel_monsters").strip().lower()
    return _TCG_ALIASES.get(cleaned, cast(SupportedTcgId, "duel_monsters"))


def build_assist_payload(
    *,
    tcg_id: str,
    format_id: str | None,
    provider_name: str,
    user_question: str,
    legality_overrides: list[str] | None = None,
) -> dict:
    resolved_tcg = normalize_tcg_id(tcg_id)
    ctx = RULESET_BUILDER.build_system_directive(
        resolved_tcg,
        format_id=format_id,
        provider_name=provider_name,
        active_legality_overrides=legality_overrides,
    )
    return {
        "system_prompt": ctx["system_directive"],
        "ruleset_version": ctx["ruleset_version"],
        "format_id": ctx["format_id"],
        "response_schema": ctx["response_schema"],
        "user_question": user_question,
    }