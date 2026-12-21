# free signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from card_tcg_ia.core.models import Card, GameState, PlayerState, Zone

# Zonas completamente privadas para el rival (solo se conoce cuántas cartas hay)
_HIDDEN_OPPONENT_ZONES = {
    "hand",
    "deck",
    "extra_deck",
    "library",
    "prizes",
    "prize_cards",
    "side_deck",
}


def _is_facedown_card(card: Card) -> bool:
    pos = card.position.strip().upper()
    if pos in {"SET", "FACEDOWN", "FACE_DOWN", "HIDDEN"}:
        return True
    return bool(card.metadata.get("face_down") or card.metadata.get("is_set"))


def _mask_card(card: Card, index: int, zone_name: str) -> Card:
    return Card(
        card_id=f"hidden_{zone_name}_{index}",
        name="Carta Oculta",
        card_type="unknown",
        atk=0,
        defense=0,
        position=card.position,
        level=0,
        rank=0,
        link_rating=0,
        pendulum_scale=None,
        card_subtype="hidden",
        metadata={"hidden": True, "zone": zone_name},
    )


def apply_fog_of_war(state: GameState, viewer_player_id: str) -> GameState:
    """
    Devuelve una copia segura de `GameState` desde la perspectiva de `viewer_player_id`:
    - El jugador conserva visibilidad de su mano y de sus propias cartas colocadas,
      pero su propio `deck`/`library` también se enmascara en orden para evitar hacer trampa.
    - Del rival se ocultan por completo `hand`, `deck`, `extra_deck`, `prizes` y cualquier
      carta colocada boca abajo en el campo (`SET` / `face_down`), preservando cantidades.
    """
    sanitized_players: dict[str, PlayerState] = {}

    for pid, p_state in state.players.items():
        is_viewer = pid == viewer_player_id
        new_zones: dict[str, Zone] = {}

        for z_name, zone in p_state.zones.items():
            lowered_zone = z_name.strip().lower()

            if is_viewer:
                # Ni siquiera el propio jugador conoce el orden exacto de su mazo sin robar
                if lowered_zone in {"deck", "library", "prizes", "prize_cards"}:
                    masked_cards = [
                        _mask_card(c, idx, lowered_zone) for idx, c in enumerate(zone.cards)
                    ]
                    new_zones[z_name] = Zone(name=zone.name, cards=masked_cards)
                else:
                    new_zones[z_name] = zone.model_copy(deep=True)
            else:
                if lowered_zone in _HIDDEN_OPPONENT_ZONES:
                    masked_cards = [
                        _mask_card(c, idx, lowered_zone) for idx, c in enumerate(zone.cards)
                    ]
                    new_zones[z_name] = Zone(name=zone.name, cards=masked_cards)
                else:
                    visible_or_set: list[Card] = []
                    for idx, c in enumerate(zone.cards):
                        if _is_facedown_card(c):
                            visible_or_set.append(_mask_card(c, idx, lowered_zone))
                        else:
                            visible_or_set.append(c.model_copy(deep=True))
                    new_zones[z_name] = Zone(name=zone.name, cards=visible_or_set)

        sanitized_players[pid] = PlayerState(
            player_id=p_state.player_id,
            name=p_state.name,
            resources=dict(p_state.resources),
            zones=new_zones,
        )

    return GameState(
        game_id=state.game_id,
        tcg_id=state.tcg_id,
        turn=state.turn,
        phase=state.phase,
        active_player_id=state.active_player_id,
        players=sanitized_players,
    )