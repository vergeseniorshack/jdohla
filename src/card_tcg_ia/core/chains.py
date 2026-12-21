# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from card_tcg_ia.core.models import Card, GameState


class ChainLinkItem(BaseModel):
    link_number: int
    controller_id: str
    card_id: str
    card_name: str
    effect_text: str
    speed: int = Field(default=1, ge=1, le=4, description="Spell Speed (1-3) o Split Second (4)")
    effect_category: str = Field(
        default="utility",
        description="negate | destroy | draw | damage | buff | summon | search | utility",
    )
    target_card_id: str | None = None


class ChainResolutionStep(BaseModel):
    resolution_order: int
    link_number: int
    controller_id: str
    card_name: str
    outcome: str
    negated: bool = False


class ChainSimulationReport(BaseModel):
    tcg_id: str
    mechanic_name: str
    resolution_direction: str
    total_links: int
    steps: list[ChainResolutionStep]
    tactical_warning: str


def infer_card_speed(tcg_id: str, card: Card) -> int:
    """Determina la velocidad reglamentaria de respuesta según el TCG y metadatos de la carta."""
    tcg = tcg_id.lower()
    raw_speed = card.metadata.get("spell_speed") or card.metadata.get("speed")
    if isinstance(raw_speed, int) and 1 <= raw_speed <= 4:
        return raw_speed

    subtype = card.card_subtype.lower()
    ctype = card.card_type.lower()

    if tcg == "duel_monsters":
        if subtype == "counter" or "counter" in ctype:
            return 3  # Counter Trap -> Spell Speed 3
        if ctype == "trap" or subtype in {"quick_play", "quick", "trigger_quick"}:
            return 2  # Quick-Play Spell / Normal & Continuous Trap / Quick Effect -> Spell Speed 2
        return 1

    if tcg == "magic":
        if bool(card.metadata.get("split_second")):
            return 4
        if ctype in {"instant", "ability"} or bool(card.metadata.get("flash")):
            return 2
        return 1

    # Pokémon TCG: acciones y habilidades secuenciales dentro del turno activo
    return 1


def can_respond_in_chain(
    tcg_id: str,
    *,
    existing_chain: list[ChainLinkItem],
    candidate_speed: int,
    is_active_turn_player: bool,
) -> tuple[bool, str]:
    """Valida si un efecto puede encadenarse legalmente al último eslabón activo."""
    tcg = tcg_id.lower()

    if tcg == "pokemon":
        if not is_active_turn_player and existing_chain:
            return False, "En Pokémon TCG no existen interrupciones rápidas durante la acción del rival."
        return True, "Efecto encolado secuencialmente para resolución de turno/checkup."

    if not existing_chain:
        if candidate_speed == 1 and not is_active_turn_player:
            return False, "Efectos de Velocidad 1 / Conjuro solo pueden iniciar en tu propio turno."
        return True, "Inicia nueva cadena/pila (Link 1)."

    prev = existing_chain[-1]

    if tcg == "duel_monsters":
        if candidate_speed < 2:
            return False, "Spell Speed 1 no puede encadenarse en respuesta a otro efecto."
        if candidate_speed < prev.speed:
            return (
                False,
                f"Se requiere al menos Spell Speed {prev.speed} para responder a {prev.card_name}.",
            )
        return True, f"Encadenamiento válido en Chain Link {len(existing_chain) + 1} (LIFO)."

    if tcg == "magic":
        if prev.speed >= 4:
            return False, "El hechizo en el tope tiene Split Second y bloquea nuevas respuestas en la pila."
        if candidate_speed < 2:
            return False, "Solo Instantáneos, habilidades activadas o cartas con Flash pueden responder en La Pila."
        return True, f"Hechizo/habilidad añadido al tope de La Pila (posición {len(existing_chain) + 1})."

    return True, "Respuesta añadida a la secuencia."


def simulate_chain_resolution(
    tcg_id: str,
    links: list[ChainLinkItem],
) -> ChainSimulationReport:
    """
    Resuelve de forma determinista una secuencia de efectos encadenados:
    - Duel Monsters y Magic resuelven en orden LIFO (del último eslabón hacia el primero),
      aplicando negaciones sobre el objetivo o eslabón inmediato anterior.
    - Pokémon TCG resuelve en orden FIFO (cola de habilidades disparadas y chequeo Pokémon).
    """
    tcg = tcg_id.lower()
    if tcg == "duel_monsters":
        mechanic, direction, lifo = "Chain Links (Spell Speed)", "LIFO", True
    elif tcg == "magic":
        mechanic, direction, lifo = "The Stack (Priority)", "LIFO", True
    else:
        mechanic, direction, lifo = "Triggered Queue & Pokémon Checkup", "FIFO", False

    ordered = list(reversed(links)) if lifo else list(links)
    negated_links: set[int] = set()
    negated_cards: set[str] = set()
    steps: list[ChainResolutionStep] = []

    for idx, item in enumerate(ordered, start=1):
        is_negated = item.link_number in negated_links or item.card_id in negated_cards
        if is_negated:
            steps.append(
                ChainResolutionStep(
                    resolution_order=idx,
                    link_number=item.link_number,
                    controller_id=item.controller_id,
                    card_name=item.card_name,
                    outcome=f"Efecto de {item.card_name} NEGADO antes de resolver.",
                    negated=True,
                )
            )
            continue

        if item.effect_category == "negate":
            if item.target_card_id:
                negated_cards.add(item.target_card_id)
                target_desc = f"carta {item.target_card_id}"
            elif item.link_number > 1:
                negated_links.add(item.link_number - 1)
                target_desc = f"Chain Link {item.link_number - 1}"
            else:
                target_desc = "siguiente acción objetivo"
            outcome = f"{item.card_name} resuelve y NIEGA {target_desc}: {item.effect_text}"
        else:
            outcome = f"{item.card_name} resuelve ({item.effect_category}): {item.effect_text}"

        steps.append(
            ChainResolutionStep(
                resolution_order=idx,
                link_number=item.link_number,
                controller_id=item.controller_id,
                card_name=item.card_name,
                outcome=outcome,
                negated=False,
            )
        )

    neg_count = sum(1 for s in steps if s.negated)
    warning = (
        f"Atención: {neg_count} eslabón(es) quedarán anulados al resolver en orden {direction}."
        if neg_count > 0
        else f"Secuencia limpia de {len(steps)} efecto(s) en orden {direction}."
    )

    return ChainSimulationReport(
        tcg_id=tcg,
        mechanic_name=mechanic,
        resolution_direction=direction,
        total_links=len(links),
        steps=steps,
        tactical_warning=warning,
    )


def summarize_board_chain_risks(SanitizedState: GameState, viewer_id: str) -> dict[str, Any]:
    """
    Analiza amenazas ocultas de respuesta en el tablero (bajo Niebla de Guerra)
    para que el LLM del jugador prediga posibles contra-cadenas del rival.
    """
    tcg = SanitizedState.tcg_id.lower()
    opp_hidden_backrow = 0
    opp_hand_count = 0
    opp_open_mana = 0

    for pid, p_state in SanitizedState.players.items():
        if pid == viewer_id:
            continue
        hand_zone = p_state.zones.get("hand")
        if hand_zone:
            opp_hand_count += len(hand_zone.cards)

        for z_name in ("spell_trap_zone", "field", "backrow"):
            z = p_state.zones.get(z_name)
            if z:
                opp_hidden_backrow += sum(
                    1 for c in z.cards if c.metadata.get("hidden") or c.position.upper() == "SET"
                )
        opp_open_mana += int(p_state.resources.get("mana", 0) or p_state.resources.get("lands_untapped", 0))

    if tcg == "duel_monsters":
        threat_level = "high" if opp_hidden_backrow >= 2 else ("medium" if opp_hidden_backrow == 1 or opp_hand_count >= 4 else "low")
        hint = (
            f"Rival tiene {opp_hidden_backrow} carta(s) colocada(s) y {opp_hand_count} en mano "
            "(posibles Quick-Play / Trap / Hand-Trap en Chain Link 2)."
        )
    elif tcg == "magic":
        threat_level = "high" if opp_open_mana >= 2 and opp_hand_count >= 2 else ("medium" if opp_open_mana >= 1 else "low")
        hint = (
            f"Rival mantiene {opp_open_mana} maná abierto y {opp_hand_count} carta(s) en mano "
            "(riesgo de Instantáneo o Counterspell en La Pila)."
        )
    else:
        threat_level = "medium" if opp_hand_count >= 5 else "low"
        hint = (
            f"Rival tiene {opp_hand_count} carta(s) en mano para su próximo turno; "
            "sin interrupción rápida en tu turno, pero cuida el Pokémon Checkup."
        )

    return {
        "mechanic": "LIFO Chain" if tcg == "duel_monsters" else ("LIFO Stack" if tcg == "magic" else "Turn Queue"),
        "counter_threat_level": threat_level,
        "opponent_hidden_set_cards": opp_hidden_backrow,
        "opponent_hand_size": opp_hand_count,
        "tactical_chain_note": hint,
    }