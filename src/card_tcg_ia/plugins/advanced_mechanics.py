from __future__ import annotations

from typing import Any

from card_tcg_ia.core.events import EventBus, GameEvent
from card_tcg_ia.core.models import Card, GameState, PlayerState, Zone

VALID_LINK_MARKERS = {
    "top",
    "bottom",
    "left",
    "right",
    "top_left",
    "top_right",
    "bottom_left",
    "bottom_right",
}

LINK_TO_ZONE_HINTS: dict[str, list[str]] = {
    "bottom": ["field", "extra_monster_zone"],
    "bottom_left": ["field"],
    "bottom_right": ["field"],
    "left": ["field", "extra_monster_zone"],
    "right": ["field", "extra_monster_zone"],
    "top": ["extra_monster_zone", "field"],
    "top_left": ["field"],
    "top_right": ["field"],
}


class AdvancedDuelMechanics:
    """Mecánicas avanzadas de Yu-Gi-Oh!: Extra Monster Zone, Link, Péndulo, Xyz y disparadores."""

    def ensure_advanced_zones(self, player: PlayerState) -> None:
        if "extra_monster_zone" not in player.zones:
            player.zones["extra_monster_zone"] = Zone(name="extra_monster_zone", cards=[])
        if "pendulum_zones" not in player.zones:
            player.zones["pendulum_zones"] = Zone(name="pendulum_zones", cards=[])

    def place_in_extra_monster_zone(
        self,
        state: GameState,
        player_id: str,
        card: Card,
        max_slots: int = 1,
        event_bus: EventBus | None = None,
    ) -> bool:
        player = state.players.get(player_id)
        if player is None:
            return False
        self.ensure_advanced_zones(player)
        emz = player.zones["extra_monster_zone"]
        if len(emz.cards) >= max_slots:
            return False
        card.position = "ATK"
        emz.cards.append(card)
        if event_bus is not None:
            event_bus.publish(
                GameEvent(
                    event_type="EXTRA_MONSTER_PLACED",
                    actor_id=player_id,
                    payload={
                        "card_id": card.card_id,
                        "card_name": card.name,
                        "zone": "extra_monster_zone",
                    },
                )
            )
        return True

    def get_link_markers(self, card: Card) -> list[str]:
        raw = card.metadata.get("link_markers") or []
        return [str(m).lower() for m in raw if str(m).lower() in VALID_LINK_MARKERS]

    def get_pointed_zones(self, card: Card) -> list[str]:
        markers = self.get_link_markers(card)
        zones: list[str] = []
        for marker in markers:
            for z in LINK_TO_ZONE_HINTS.get(marker, []):
                if z not in zones:
                    zones.append(z)
        return zones

    def set_pendulum_scale(
        self,
        state: GameState,
        player_id: str,
        card_id: str,
        side: str = "left",
        event_bus: EventBus | None = None,
    ) -> bool:
        if state.phase not in ("main_1", "main_2") or state.active_player_id != player_id:
            return False
        player = state.players.get(player_id)
        if player is None:
            return False
        self.ensure_advanced_zones(player)
        hand = player.zones.get("hand")
        p_zone = player.zones["pendulum_zones"]
        if hand is None or len(p_zone.cards) >= 2:
            return False

        idx = next((i for i, c in enumerate(hand.cards) if c.card_id == card_id), None)
        if idx is None:
            return False
        card = hand.cards[idx]
        scale = card.metadata.get("pendulum_scale", card.metadata.get("scale_min"))
        if scale is None:
            return False

        card.position = "ATK"
        card.metadata["pendulum_side"] = "right" if side == "right" else "left"
        card.metadata["pendulum_scale"] = int(scale)
        p_zone.cards.append(hand.cards.pop(idx))

        if event_bus is not None:
            event_bus.publish(
                GameEvent(
                    event_type="PENDULUM_SCALE_SET",
                    actor_id=player_id,
                    payload={
                        "card_id": card.card_id,
                        "card_name": card.name,
                        "side": card.metadata["pendulum_side"],
                        "scale": card.metadata["pendulum_scale"],
                    },
                )
            )
        return True

    def get_pendulum_summon_range(self, player: PlayerState) -> tuple[int, int] | None:
        self.ensure_advanced_zones(player)
        p_cards = player.zones["pendulum_zones"].cards
        if len(p_cards) < 2:
            return None
        s1 = p_cards[0].metadata.get("pendulum_scale")
        s2 = p_cards[1].metadata.get("pendulum_scale")
        if s1 is None or s2 is None:
            return None
        low, high = sorted((int(s1), int(s2)))
        if high - low <= 1:
            return None
        return (low + 1, high - 1)

    def can_pendulum_summon_card(self, player: PlayerState, card: Card) -> bool:
        bounds = self.get_pendulum_summon_range(player)
        if bounds is None:
            return False
        min_lvl, max_lvl = bounds
        return min_lvl <= int(card.level) <= max_lvl

    def attach_xyz_materials(self, xyz_card: Card, materials: list[Card]) -> None:
        existing: list[dict[str, Any]] = list(xyz_card.metadata.get("xyz_materials") or [])
        for mat in materials:
            existing.append(
                {
                    "card_id": mat.card_id,
                    "name": mat.name,
                    "level": mat.level,
                    "card_type": mat.card_type,
                    "metadata": dict(mat.metadata),
                }
            )
        xyz_card.metadata["xyz_materials"] = existing

    def detach_xyz_material(
        self,
        state: GameState,
        player_id: str,
        xyz_card_id: str,
        event_bus: EventBus | None = None,
    ) -> dict[str, Any] | None:
        player = state.players.get(player_id)
        if player is None:
            return None
        self.ensure_advanced_zones(player)
        zones_to_check = [player.zones.get("field"), player.zones.get("extra_monster_zone")]
        xyz_card: Card | None = None
        for z in zones_to_check:
            if z:
                xyz_card = next((c for c in z.cards if c.card_id == xyz_card_id), None)
                if xyz_card is not None:
                    break
        if xyz_card is None:
            return None

        materials: list[dict[str, Any]] = list(xyz_card.metadata.get("xyz_materials") or [])
        if not materials:
            return None

        detached = materials.pop(0)
        xyz_card.metadata["xyz_materials"] = materials

        is_token = detached.get("card_type", "").lower() == "token" or bool(
            detached.get("metadata", {}).get("is_token")
        )
        graveyard = player.zones.get("graveyard")
        if graveyard is not None and not is_token:
            graveyard.cards.append(
                Card(
                    card_id=detached["card_id"],
                    name=detached["name"],
                    card_type=detached.get("card_type", "monster"),
                    level=int(detached.get("level", 1)),
                    metadata=dict(detached.get("metadata") or {}),
                )
            )

        if event_bus is not None:
            event_bus.publish(
                GameEvent(
                    event_type="XYZ_MATERIAL_DETACHED",
                    actor_id=player_id,
                    payload={
                        "xyz_card_id": xyz_card.card_id,
                        "xyz_card_name": xyz_card.name,
                        "material_id": detached["card_id"],
                        "material_name": detached["name"],
                        "remaining_materials": len(materials),
                    },
                )
            )
        return detached

    def change_battle_position(
        self,
        state: GameState,
        player_id: str,
        card_id: str,
        new_position: str | None = None,
        event_bus: EventBus | None = None,
    ) -> bool:
        if state.active_player_id != player_id or state.phase not in ("main_1", "main_2"):
            return False
        player = state.players.get(player_id)
        if player is None:
            return False
        field_zone = player.zones.get("field")
        if field_zone is None:
            return False

        card = next((c for c in field_zone.cards if c.card_id == card_id), None)
        if card is None:
            return False
        if card.metadata.get("summoned_turn") == state.turn:
            return False
        if card.metadata.get("attacked_turn") == state.turn:
            return False
        if card.metadata.get("position_changed_turn") == state.turn:
            return False

        current = card.position if card.position in ("ATK", "DEF") else "ATK"
        target_pos = new_position if new_position in ("ATK", "DEF") else ("DEF" if current == "ATK" else "ATK")
        if target_pos == current:
            return False

        card.position = target_pos
        card.metadata["position_changed_turn"] = state.turn

        if event_bus is not None:
            event_bus.publish(
                GameEvent(
                    event_type="POSITION_CHANGED",
                    actor_id=player_id,
                    payload={
                        "card_id": card.card_id,
                        "card_name": card.name,
                        "from_position": current,
                        "to_position": target_pos,
                    },
                )
            )
        return True

    def trigger_phase_effects(
        self,
        state: GameState,
        phase: str,
        event_bus: EventBus | None = None,
    ) -> list[dict[str, Any]]:
        triggered: list[dict[str, Any]] = []
        for pid, player in state.players.items():
            for zname in ("field", "spell_trap_zone", "field_spell", "pendulum_zones"):
                zone = player.zones.get(zname)
                if not zone:
                    continue
                for card in zone.cards:
                    trigger_phase = str(card.metadata.get("phase_trigger", "")).lower()
                    if trigger_phase == phase.lower():
                        atk_bonus = int(card.metadata.get("phase_atk_delta", 0))
                        lp_delta = int(card.metadata.get("phase_lp_delta", 0))
                        if atk_bonus != 0 and zname == "field":
                            card.atk = max(0, int(card.atk) + atk_bonus)
                        if lp_delta != 0:
                            player.resources["lp"] = max(0, int(player.resources.get("lp", 0)) + lp_delta)
                        info = {
                            "player_id": pid,
                            "card_id": card.card_id,
                            "card_name": card.name,
                            "phase": phase,
                            "atk_delta": atk_bonus,
                            "lp_delta": lp_delta,
                        }
                        triggered.append(info)
                        if event_bus is not None:
                            event_bus.publish(
                                GameEvent(
                                    event_type="PHASE_TRIGGER_ACTIVATED",
                                    actor_id=pid,
                                    payload=info,
                                )
                            )
        return triggered

    def trigger_battle_effects(
        self,
        state: GameState,
        step: str,
        attacker_id: str,
        attacker_card: Card,
        defender_card: Card | None = None,
        event_bus: EventBus | None = None,
    ) -> list[dict[str, Any]]:
        triggered: list[dict[str, Any]] = []
        step_key = step.lower()
        for card in (attacker_card, defender_card):
            if card is None:
                continue
            if str(card.metadata.get("battle_trigger", "")).lower() == step_key:
                atk_bonus = int(card.metadata.get("battle_atk_delta", 0))
                if atk_bonus != 0:
                    card.atk = max(0, int(card.atk) + atk_bonus)
                info = {
                    "step": step_key,
                    "card_id": card.card_id,
                    "card_name": card.name,
                    "atk_delta": atk_bonus,
                }
                triggered.append(info)
                if event_bus is not None:
                    event_bus.publish(
                        GameEvent(
                            event_type="BATTLE_TRIGGER_ACTIVATED",
                            actor_id=attacker_id,
                            payload=info,
                        )
                    )
        return triggered