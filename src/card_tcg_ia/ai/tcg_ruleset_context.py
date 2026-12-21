# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

SupportedTcgId = Literal["duel_monsters", "pokemon", "magic"]


@dataclass(frozen=True)
class TcgRulesetSpec:
    tcg_id: SupportedTcgId
    ruleset_version: str
    default_format: str
    supported_formats: tuple[str, ...]
    core_mechanics: tuple[str, ...]
    deck_rules_summary: str
    banlist_notes: tuple[str, ...] = field(default_factory=tuple)


_RULESET_REGISTRY: dict[SupportedTcgId, TcgRulesetSpec] = {
    "duel_monsters": TcgRulesetSpec(
        tcg_id="duel_monsters",
        ruleset_version="ygo-2026.1",
        default_format="speed_duel",
        supported_formats=("speed_duel", "master_duel"),
        core_mechanics=(
            "Skills de personaje",
            "Cadena de efectos (LIFO)",
            "Invocaciones Especiales / Extra Deck",
            "Evaluación post-duelo por cofres",
        ),
        deck_rules_summary="Speed Duel: 20-30 main / máx. 3 copias; Master Duel: 40-60 main.",
        banlist_notes=("Respetar Forbidden/Limited/Semi-Limited por formato.",),
    ),
    "pokemon": TcgRulesetSpec(
        tcg_id="pokemon",
        ruleset_version="pkm-2026.1",
        default_format="standard",
        supported_formats=("standard", "pocket"),
        core_mechanics=(
            "Cartas de Premio (6 Standard / 3 Pocket)",
            "Evoluciones y Pokémon ex",
            "Debilidad y Resistencia",
            "Conversión de duplicados >4 a Trade Credits",
        ),
        deck_rules_summary="Standard: 60 cartas exactas (máx. 4 copias, Energías Básicas libres); Pocket: 20 cartas.",
        banlist_notes=("Validar rotación de bloque vigente y al menos 1 Pokémon Básico.",),
    ),
    "magic": TcgRulesetSpec(
        tcg_id="magic",
        ruleset_version="mtg-2026.1",
        default_format="standard_bo1",
        supported_formats=("standard_bo1", "standard_bo3", "brawl_commander"),
        core_mechanics=(
            "Pila (Stack) y prioridades",
            "Identidad de color en Commander/Brawl",
            "Wildcard Wheel y The Vault",
            "Escalera Ranked con Pips hasta Mythic",
        ),
        deck_rules_summary="Standard: 60+ cartas + sideboard <=15; Brawl/Commander: 100 Singleton con Comandante.",
        banlist_notes=("Aplicar bans/erratas vigentes y restricción de identidad de maná.",),
    ),
}


class TcgPromptContextBuilder:
    """Construye un contexto normativo uniforme para cualquier proveedor BYOK."""

    def __init__(self, registry: dict[SupportedTcgId, TcgRulesetSpec] | None = None) -> None:
        self._registry = registry or _RULESET_REGISTRY

    def get_ruleset(self, tcg_id: SupportedTcgId) -> TcgRulesetSpec:
        return self._registry[tcg_id]

    def build_system_directive(
        self,
        tcg_id: SupportedTcgId,
        *,
        format_id: str | None = None,
        provider_name: str = "byok-generic",
        active_legality_overrides: list[str] | None = None,
    ) -> dict:
        spec = self.get_ruleset(tcg_id)
        effective_format = format_id or spec.default_format
        overrides = active_legality_overrides or []

        directive_text = (
            f"[TCG={spec.tcg_id} | RULESET={spec.ruleset_version} | FORMAT={effective_format} | PROVIDER_AGNOSTIC={provider_name}]\n"
            f"Mecánicas activas: {', '.join(spec.core_mechanics)}.\n"
            f"Reglas de mazo: {spec.deck_rules_summary}\n"
            f"Notas de legalidad: {' '.join(spec.banlist_notes + tuple(overrides))}"
        )
        return {
            "tcg_id": spec.tcg_id,
            "ruleset_version": spec.ruleset_version,
            "format_id": effective_format,
            "supported_formats": list(spec.supported_formats),
            "system_directive": directive_text,
            "response_schema": {
                "recommended_action": "string",
                "rationale": "string",
                "risk_level": "low|medium|high",
                "cited_rules_or_cards": ["string"],
            },
        }