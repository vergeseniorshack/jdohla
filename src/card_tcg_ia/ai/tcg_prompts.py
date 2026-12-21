# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import hashlib
import json
from typing import Any

from card_tcg_ia.ai.models import (
    AssistantMode,
    OpponentScoutingReport,
    PlayerLearningProfile,
)

TCG_DOCTRINE_BY_ID: dict[str, str] = {
    "duel_monsters": (
        "Especialista competitivo en Yu-Gi-Oh! (Duel Monsters). "
        "Prioridades: ventaja de cartas, límite de 1 Normal Summon por turno, cadenas LIFO y Spell Speed (1/2/3), "
        "lectura de cartas Set en Spell/Trap Zone, tributos/Dioses Egipcios/Extra Deck y cálculo de letal sobre 8000 LP."
    ),
    "pokemon": (
        "Especialista competitivo en Pokémon TCG. "
        "Prioridades: carrera de cartas de Premio (cuidado con Pokémon Rule Box ex/V/VMAX que ceden 2-3 premios), "
        "límite de 1 Energía de mano y 1 Supporter por turno, gestión de Banca, coste de Retirada y Condiciones Especiales."
    ),
    "magic": (
        "Especialista competitivo en Magic: The Gathering. "
        "Prioridades: eficiencia de curva de maná y límite de 1 tierra por turno, uso de la Pila (Stack) e Instant-speed, "
        "lectura de tierras enderezadas del rival (posibles contrahechizos/trucos de combate) y matemática de bloqueadores."
    ),
    "generic": (
        "Especialista táctico Multi-TCG. "
        "Prioridades: tempo de mesa, eficiencia de recursos, evaluación de riesgo y ventaja de cartas."
    ),
}

PUBLIC_ZONES_HINT = {
    "field",
    "spell_trap_zone",
    "field_spell",
    "graveyard",
    "banished",
    "active",
    "bench",
    "discard",
    "stadium",
    "lost_zone",
    "battlefield",
    "exile",
    "stack",
    "command",
}


def _iter_players(state: Any) -> list[tuple[str, Any]]:
    players = getattr(state, "players", None)
    if isinstance(players, dict):
        return [(str(pid), p) for pid, p in players.items()]
    if isinstance(players, list):
        out: list[tuple[str, Any]] = []
        for idx, p in enumerate(players):
            pid = str(getattr(p, "player_id", getattr(p, "id", f"p{idx + 1}")))
            out.append((pid, p))
        return out
    return []


def _summarize_card(card: Any) -> str:
    name = str(getattr(card, "name", "Card"))
    cost = getattr(card, "cost", None)
    atk = getattr(card, "attack", getattr(card, "atk", None))
    defense = getattr(card, "defense", getattr(card, "hp", None))
    parts = [name]
    if atk is not None or defense is not None:
        parts.append(f"{atk if atk is not None else '-'}/{defense if defense is not None else '-'}")
    elif cost is not None:
        parts.append(f"c:{cost}")
    return "(".join([parts[0], f"{parts[1]})"]) if len(parts) > 1 else parts[0]


def _extract_zone_cards(zone_obj: Any) -> list[Any]:
    if isinstance(zone_obj, list):
        return zone_obj
    cards = getattr(zone_obj, "cards", None)
    if isinstance(cards, list):
        return cards
    return []


def _resolve_turn_number(state: Any) -> int:
    for attr in ("turn_number", "turn", "current_turn"):
        val = getattr(state, attr, None)
        if isinstance(val, int):
            return val
    return 1


def _resolve_phase_name(state: Any) -> str:
    for attr in ("current_phase", "phase"):
        val = getattr(state, attr, None)
        if val is not None:
            return str(getattr(val, "value", val))
    return "main"


def build_compact_board_digest(
    state: Any,
    perspective_player_id: str | None = None,
) -> dict[str, Any]:
    """
    Comprime un `GameState` de cualquier TCG a un diccionario ligero (~220-450 tokens)
    respetando información oculta (no revela la mano privada ni el tope del mazo rival).
    """
    tcg_id = str(getattr(state, "tcg_id", "generic")).lower()
    active_pid = str(getattr(state, "active_player_id", ""))
    viewer_id = perspective_player_id or active_pid

    players_summary: dict[str, Any] = {}
    for pid, p_state in _iter_players(state):
        lp = getattr(p_state, "life_points", None)
        resources = getattr(p_state, "resources", {}) or {}
        raw_zones = getattr(p_state, "zones", {}) or {}

        visible_zones: dict[str, Any] = {}
        zone_counts: dict[str, int] = {}

        if isinstance(raw_zones, dict):
            for z_name, z_val in raw_zones.items():
                cards = _extract_zone_cards(z_val)
                zone_counts[str(z_name)] = len(cards)
                z_lower = str(z_name).lower()
                if z_lower == "hand" and pid == viewer_id:
                    visible_zones["hand"] = [_summarize_card(c) for c in cards[:10]]
                elif z_lower in PUBLIC_ZONES_HINT and cards:
                    visible_zones[str(z_name)] = [_summarize_card(c) for c in cards[:8]]

        players_summary[pid] = {
            "is_perspective_player": pid == viewer_id,
            "life_points": lp,
            "resources": resources,
            "zone_counts": zone_counts,
            "visible_zones": visible_zones,
        }

    return {
        "game_id": str(getattr(state, "game_id", "local-duel")),
        "tcg_id": tcg_id,
        "turn": _resolve_turn_number(state),
        "phase": _resolve_phase_name(state),
        "active_player_id": active_pid,
        "players": players_summary,
    }


def compute_board_state_hash(
    digest: dict[str, Any],
    mode: AssistantMode,
) -> str:
    canonical = json.dumps({"mode": mode.value, "digest": digest}, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:20]


def build_system_prompt(tcg_id: str, mode: AssistantMode) -> str:
    doctrine = TCG_DOCTRINE_BY_ID.get(tcg_id.lower(), TCG_DOCTRINE_BY_ID["generic"])
    return (
        f"Eres el Copiloto Táctico oficial de Card TCG IA. {doctrine}\n"
        f"Modo actual: {mode.value}.\n"
        "REGLA CRÍTICA: La jugada base heurística ya fue pre-validada por el motor de reglas; "
        "úsala como ancla legal, enriquécela con lectura estratégica del rival y aprendizaje del jugador.\n"
        "Responde ESTRICTAMENTE con un objeto JSON válido con estas llaves:\n"
        '{\n'
        '  "headline": "Frase táctica breve y directa",\n'
        '  "action_type": "Código de acción recomendado",\n'
        '  "card_name": "Nombre de carta clave o null",\n'
        '  "rationale": "Por qué esta jugada maximiza ventaja en este TCG",\n'
        '  "expected_impact": "Impacto esperado en mesa/recursos/premios",\n'
        '  "risk_level": "low | medium | high | critical",\n'
        '  "opponent_read": "Lectura psicológica o técnica del rival",\n'
        '  "learning_note": "Consejo personalizado según historial del jugador",\n'
        '  "win_probability_estimate": 0.55,\n'
        '  "narration_line": "Línea épica breve estilo anime acorde a la situación"\n'
        '}'
    )


def build_user_prompt(
    *,
    board_digest: dict[str, Any],
    heuristic_baseline: dict[str, Any],
    player_profile: PlayerLearningProfile,
    opponent_scouting: OpponentScoutingReport,
    recent_events: list[str] | None = None,
    extra_question: str | None = None,
) -> str:
    events_slice = (recent_events or [])[-10:]
    lines = [
        f"MEMORIA_JUGADOR: {player_profile.to_compact_prompt_line()}",
        f"SCOUTING_RIVAL: {opponent_scouting.to_compact_prompt_line()}",
        f"ANCLA_HEURISTICA_VALIDADA: {json.dumps(heuristic_baseline, ensure_ascii=False)}",
        f"TABLERO_ACTUAL: {json.dumps(board_digest, ensure_ascii=False)}",
    ]
    if events_slice:
        lines.append(f"EVENTOS_RECIENTES: {json.dumps(events_slice, ensure_ascii=False)}")
    if extra_question:
        lines.append(f"CONSULTA_JUGADOR: {extra_question.strip()}")
    return "\n".join(lines)