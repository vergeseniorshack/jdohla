# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
﻿from card_tcg_ia.core.events import EventBus, GameEvent
from card_tcg_ia.core.models import GameState


class GameEngine:
    """Motor agnóstico que muta el estado de la partida y emite eventos."""

    def __init__(self, state: GameState, event_bus: EventBus | None = None) -> None:
        self.state = state
        self.event_bus = event_bus or EventBus()
        self.winner_id: str | None = None
        self.game_over: bool = False

    def draw_card(self, player_id: str, deck_zone: str = "deck", hand_zone: str = "hand") -> str | None:
        player = self.state.players[player_id]
        deck = player.zones[deck_zone]
        if not deck.cards:
            self.event_bus.publish(
                GameEvent(
                    event_type="DECK_EMPTY",
                    actor_id=player_id,
                    payload={"zone": deck_zone},
                )
            )
            return None

        card = deck.cards.pop(0)
        player.zones[hand_zone].cards.append(card)
        self.event_bus.publish(
            GameEvent(
                event_type="CARD_DRAWN",
                actor_id=player_id,
                payload={"card_id": card.card_id, "card_name": card.name},
            )
        )
        return card.card_id

    def play_card(self, player_id: str, card_id: str, hand_zone: str = "hand", field_zone: str = "field") -> bool:
        player = self.state.players[player_id]
        hand = player.zones[hand_zone]
        for idx, card in enumerate(hand.cards):
            if card.card_id == card_id:
                moved = hand.cards.pop(idx)
                player.zones[field_zone].cards.append(moved)
                self.event_bus.publish(
                    GameEvent(
                        event_type="CARD_PLAYED",
                        actor_id=player_id,
                        payload={
                            "card_id": moved.card_id,
                            "card_name": moved.name,
                            "to_zone": field_zone,
                        },
                    )
                )
                return True
        return False

    def advance_phase(self, next_phase: str) -> str:
        previous_phase = self.state.phase
        self.state.phase = next_phase
        self.event_bus.publish(
            GameEvent(
                event_type="PHASE_CHANGED",
                actor_id=self.state.active_player_id,
                payload={
                    "turn": self.state.turn,
                    "from_phase": previous_phase,
                    "to_phase": next_phase,
                },
            )
        )
        return self.state.phase

    def attack(
        self,
        attacker_id: str,
        card_id: str,
        defender_id: str,
        defender_card_id: str | None = None,
        field_zone: str = "field",
    ) -> int:
        attacker_player = self.state.players[attacker_id]
        defender_player = self.state.players[defender_id]

        attacker_field = attacker_player.zones.get(field_zone)
        attacker_card = next(
            (c for c in (attacker_field.cards if attacker_field else []) if c.card_id == card_id),
            None,
        )
        if attacker_card is None or attacker_field is None:
            return 0

        defender_field = defender_player.zones.get(field_zone)
        defender_cards = defender_field.cards if defender_field else []

        target_card = None
        if defender_card_id:
            target_card = next((c for c in defender_cards if c.card_id == defender_card_id), None)
        elif defender_cards:
            target_card = defender_cards[0]

        def _destroy_card(owner_player_id: str, card_to_destroy_id: str) -> str:
            owner = self.state.players[owner_player_id]
            f_zone = owner.zones.get(field_zone)
            if not f_zone:
                return card_to_destroy_id
            for idx, c in enumerate(f_zone.cards):
                if c.card_id == card_to_destroy_id:
                    removed = f_zone.cards.pop(idx)
                    is_token = getattr(removed, "card_type", "").lower() == "token" or bool(
                        getattr(removed, "metadata", {}).get("is_token")
                    )
                    graveyard = owner.zones.get("graveyard")
                    if graveyard is not None and not is_token:
                        graveyard.cards.append(removed)

                    st_zone = owner.zones.get("spell_trap_zone")
                    if st_zone is not None and graveyard is not None:
                        kept_st = []
                        for st_card in st_zone.cards:
                            if (
                                st_card.card_type == "spell"
                                and (st_card.card_subtype or "").lower() == "equip"
                                and st_card.metadata.get("equipped_to") == card_to_destroy_id
                            ):
                                st_card.metadata.pop("equipped_to", None)
                                graveyard.cards.append(st_card)
                            else:
                                kept_st.append(st_card)
                        st_zone.cards = kept_st
                    return removed.name
            return card_to_destroy_id

        damage = 0
        target_player_id = defender_id
        destroyed_cards: list[str] = []

        if target_card is None:
            damage = max(0, int(attacker_card.atk))
            target_player_id = defender_id
        else:
            atk_val = int(attacker_card.atk)
            is_defense = getattr(target_card, "position", "ATK") == "DEF"
            target_stat = int(target_card.defense) if is_defense else int(target_card.atk)

            if is_defense:
                if atk_val > target_stat:
                    destroyed_cards.append(_destroy_card(defender_id, target_card.card_id))
                damage = 0
                target_player_id = defender_id
            else:
                if atk_val > target_stat:
                    destroyed_cards.append(_destroy_card(defender_id, target_card.card_id))
                    damage = atk_val - target_stat
                    target_player_id = defender_id
                elif atk_val < target_stat:
                    destroyed_cards.append(_destroy_card(attacker_id, attacker_card.card_id))
                    damage = target_stat - atk_val
                    target_player_id = attacker_id
                else:
                    destroyed_cards.append(_destroy_card(defender_id, target_card.card_id))
                    destroyed_cards.append(_destroy_card(attacker_id, attacker_card.card_id))
                    damage = 0
                    target_player_id = defender_id

        target_player = self.state.players[target_player_id]
        current_lp = int(target_player.resources.get("lp", 0))
        new_lp = max(0, current_lp - damage)
        target_player.resources["lp"] = new_lp

        self.event_bus.publish(
            GameEvent(
                event_type="DAMAGE_DEALT",
                actor_id=attacker_id,
                payload={
                    "target_player_id": target_player_id,
                    "card_id": attacker_card.card_id,
                    "card_name": attacker_card.name,
                    "defender_card_name": target_card.name if target_card else None,
                    "defender_position": getattr(target_card, "position", None) if target_card else None,
                    "destroyed_cards": destroyed_cards,
                    "damage": damage,
                    "remaining_lp": new_lp,
                },
            )
        )

        if new_lp <= 0 and not self.game_over:
            self.game_over = True
            winner_id = next((pid for pid in self.state.players if pid != target_player_id), attacker_id)
            self.winner_id = winner_id
            self.event_bus.publish(
                GameEvent(
                    event_type="GAME_OVER",
                    actor_id=winner_id,
                    payload={
                        "winner_id": winner_id,
                        "loser_id": target_player_id,
                        "reason": "lp_zero",
                    },
                )
            )

        return damage

    def end_turn(self, next_player_id: str, first_phase: str = "draw") -> int:
        previous_player = self.state.active_player_id
        self.event_bus.publish(
            GameEvent(
                event_type="TURN_ENDED",
                actor_id=previous_player,
                payload={"turn": self.state.turn},
            )
        )
        self.state.turn += 1
        self.state.active_player_id = next_player_id
        self.state.phase = first_phase
        self.event_bus.publish(
            GameEvent(
                event_type="TURN_STARTED",
                actor_id=next_player_id,
                payload={"turn": self.state.turn, "phase": self.state.phase},
            )
        )
        return self.state.turn
