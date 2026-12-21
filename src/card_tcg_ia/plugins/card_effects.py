from __future__ import annotations

from typing import Any, Callable

from card_tcg_ia.core.events import EventBus, GameEvent
from card_tcg_ia.core.models import Card, GameState

EffectHandler = Callable[[GameState, str, Card, dict[str, Any], EventBus | None], bool]


def _is_token_card(card: Card) -> bool:
    return card.card_type.lower() == "token" or bool(card.metadata.get("is_token"))


class CardEffectRegistry:
    """Registro extensible de efectos específicos por clave o card_id."""

    def __init__(self) -> None:
        self._handlers: dict[str, EffectHandler] = {}
        self._register_builtin_effects()

    def register(self, key: str, handler: EffectHandler) -> None:
        if not key or not key.strip():
            raise ValueError("La clave del efecto no puede estar vacía.")
        self._handlers[key.strip().lower()] = handler

    def get(self, key: str | None) -> EffectHandler | None:
        if not key:
            return None
        return self._handlers.get(str(key).strip().lower())

    def execute(
        self,
        state: GameState,
        player_id: str,
        card: Card,
        context: dict[str, Any] | None = None,
        event_bus: EventBus | None = None,
    ) -> bool:
        ctx = dict(context or {})
        effect_key = (
            ctx.get("effect_key")
            or card.metadata.get("effect_key")
            or card.card_id
        )
        handler = self.get(str(effect_key))
        if handler is None:
            return False
        ok = handler(state, player_id, card, ctx, event_bus)
        if ok and event_bus is not None:
            event_bus.publish(
                GameEvent(
                    event_type="CARD_EFFECT_RESOLVED",
                    actor_id=player_id,
                    payload={
                        "card_id": card.card_id,
                        "card_name": card.name,
                        "effect_key": str(effect_key),
                    },
                )
            )
        return ok

    def _register_builtin_effects(self) -> None:
        self.register("draw_cards", self._effect_draw_cards)
        self.register("boost_atk", self._effect_boost_atk)
        self.register("destroy_target", self._effect_destroy_target)
        self.register("banish_target", self._effect_banish_target)
        self.register("gain_lp", self._effect_gain_lp)
        self.register("revive_from_graveyard", self._effect_revive_from_graveyard)
        self.register("mill_cards", self._effect_mill_cards)

    @staticmethod
    def _effect_draw_cards(
        state: GameState,
        player_id: str,
        card: Card,
        ctx: dict[str, Any],
        event_bus: EventBus | None,
    ) -> bool:
        count = max(1, int(ctx.get("count", card.metadata.get("draw_count", 1))))
        player = state.players.get(player_id)
        if player is None:
            return False
        deck = player.zones.get("deck")
        hand = player.zones.get("hand")
        if deck is None or hand is None:
            return False
        drawn = 0
        for _ in range(count):
            if not deck.cards:
                break
            moved = deck.cards.pop(0)
            hand.cards.append(moved)
            drawn += 1
            if event_bus is not None:
                event_bus.publish(
                    GameEvent(
                        event_type="CARD_DRAWN",
                        actor_id=player_id,
                        payload={"card_id": moved.card_id, "card_name": moved.name},
                    )
                )
        return drawn > 0

    @staticmethod
    def _effect_boost_atk(
        state: GameState,
        player_id: str,
        card: Card,
        ctx: dict[str, Any],
        event_bus: EventBus | None,
    ) -> bool:
        amount = int(ctx.get("amount", card.metadata.get("atk_boost", 500)))
        target_id = ctx.get("target_card_id")
        player = state.players.get(player_id)
        if player is None:
            return False
        field_zone = player.zones.get("field")
        if field_zone is None or not field_zone.cards:
            return False
        target = next((c for c in field_zone.cards if c.card_id == target_id), None) or field_zone.cards[0]
        target.atk = max(0, int(target.atk) + amount)
        return True

    @staticmethod
    def _effect_destroy_target(
        state: GameState,
        player_id: str,
        card: Card,
        ctx: dict[str, Any],
        event_bus: EventBus | None,
    ) -> bool:
        target_id = ctx.get("target_card_id")
        if not target_id:
            return False
        for pid, pstate in state.players.items():
            for zname in ("field", "extra_monster_zone", "spell_trap_zone", "field_spell"):
                zone = pstate.zones.get(zname)
                if not zone:
                    continue
                for idx, c in enumerate(zone.cards):
                    if c.card_id == target_id:
                        removed = zone.cards.pop(idx)
                        gy = pstate.zones.get("graveyard")
                        if gy is not None and not _is_token_card(removed):
                            gy.cards.append(removed)
                        return True
        return False

    @staticmethod
    def _effect_banish_target(
        state: GameState,
        player_id: str,
        card: Card,
        ctx: dict[str, Any],
        event_bus: EventBus | None,
    ) -> bool:
        target_id = ctx.get("target_card_id")
        if not target_id:
            return False
        for pid, pstate in state.players.items():
            for zname in ("field", "extra_monster_zone", "spell_trap_zone", "field_spell", "graveyard"):
                zone = pstate.zones.get(zname)
                if not zone:
                    continue
                for idx, c in enumerate(zone.cards):
                    if c.card_id == target_id:
                        removed = zone.cards.pop(idx)
                        banished = pstate.zones.get("banished")
                        if banished is not None and not _is_token_card(removed):
                            banished.cards.append(removed)
                        return True
        return False

    @staticmethod
    def _effect_gain_lp(
        state: GameState,
        player_id: str,
        card: Card,
        ctx: dict[str, Any],
        event_bus: EventBus | None,
    ) -> bool:
        amount = max(0, int(ctx.get("amount", card.metadata.get("lp_gain", 1000))))
        player = state.players.get(player_id)
        if player is None:
            return False
        player.resources["lp"] = int(player.resources.get("lp", 0)) + amount
        return True

    @staticmethod
    def _effect_revive_from_graveyard(
        state: GameState,
        player_id: str,
        card: Card,
        ctx: dict[str, Any],
        event_bus: EventBus | None,
    ) -> bool:
        target_id = ctx.get("target_card_id")
        player = state.players.get(player_id)
        if player is None:
            return False
        gy = player.zones.get("graveyard")
        field_zone = player.zones.get("field")
        if gy is None or field_zone is None or len(field_zone.cards) >= 5:
            return False
        idx = next((i for i, c in enumerate(gy.cards) if not target_id or c.card_id == target_id), None)
        if idx is None:
            return False
        revived = gy.cards.pop(idx)
        pos = ctx.get("position", "ATK")
        revived.position = pos if pos in ("ATK", "DEF") else "ATK"
        field_zone.cards.append(revived)
        return True

    @staticmethod
    def _effect_mill_cards(
        state: GameState,
        player_id: str,
        card: Card,
        ctx: dict[str, Any],
        event_bus: EventBus | None,
    ) -> bool:
        count = max(1, int(ctx.get("count", card.metadata.get("mill_count", 1))))
        target_pid = str(ctx.get("target_player_id") or player_id)
        target_player = state.players.get(target_pid)
        if target_player is None:
            return False
        deck = target_player.zones.get("deck")
        gy = target_player.zones.get("graveyard")
        if deck is None or gy is None:
            return False
        milled = 0
        for _ in range(count):
            if not deck.cards:
                break
            moved = deck.cards.pop(0)
            if not _is_token_card(moved):
                gy.cards.append(moved)
            milled += 1
        return milled > 0