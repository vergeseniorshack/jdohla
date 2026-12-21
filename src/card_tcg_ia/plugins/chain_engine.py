# free signals: https://194-242-56-10.sslip.io/m/gh
from dataclasses import dataclass, field
from typing import Any, Callable
from card_tcg_ia.core.events import EventBus, GameEvent
from card_tcg_ia.core.models import GameState


@dataclass
class ChainLink:
    """Representa un eslabón dentro de una Cadena (Chain) en orden LIFO."""

    link_index: int
    player_id: str
    source_id: str
    source_name: str
    spell_speed: int
    effect_type: str = "effect"
    payload: dict[str, Any] = field(default_factory=dict)
    negated: bool = False
    resolver: Callable[[GameState, "ChainLink"], Any] | None = None


class ChainResolver:
    """Gestiona la construcción y resolución LIFO de una Cadena con reglas de Spell Speed."""

    def __init__(self, event_bus: EventBus | None = None) -> None:
        self.event_bus = event_bus
        self.links: list[ChainLink] = []

    def clear(self) -> None:
        self.links.clear()

    def can_chain(self, incoming_speed: int) -> bool:
        if incoming_speed < 1 or incoming_speed > 3:
            return False
        if not self.links:
            return True
        top_speed = self.links[-1].spell_speed
        if top_speed == 3:
            return incoming_speed == 3
        return incoming_speed >= top_speed

    def add_link(
        self,
        state: GameState,
        player_id: str,
        source_id: str,
        source_name: str,
        spell_speed: int,
        effect_type: str = "effect",
        payload: dict[str, Any] | None = None,
        resolver: Callable[[GameState, ChainLink], Any] | None = None,
    ) -> ChainLink | None:
        if not self.can_chain(spell_speed):
            return None

        link = ChainLink(
            link_index=len(self.links) + 1,
            player_id=player_id,
            source_id=source_id,
            source_name=source_name,
            spell_speed=spell_speed,
            effect_type=effect_type,
            payload=dict(payload or {}),
            resolver=resolver,
        )
        self.links.append(link)

        if self.event_bus is not None:
            self.event_bus.publish(
                GameEvent(
                    event_type="CHAIN_LINK_ADDED",
                    actor_id=player_id,
                    payload={
                        "chain_link": link.link_index,
                        "card_id": source_id,
                        "card_name": source_name,
                        "spell_speed": spell_speed,
                        "effect_type": effect_type,
                    },
                )
            )
        return link

    def negate_link(self, link_index: int) -> bool:
        for link in self.links:
            if link.link_index == link_index:
                link.negated = True
                return True
        return False

    def resolve_chain(self, state: GameState) -> list[dict[str, Any]]:
        """Resuelve los eslabones en orden inverso (LIFO: último en entrar, primero en resolver)."""
        results: list[dict[str, Any]] = []
        while self.links:
            link = self.links.pop()
            outcome: Any = None
            if not link.negated and link.resolver is not None:
                outcome = link.resolver(state, link)
            results.append(
                {
                    "chain_link": link.link_index,
                    "card_id": link.source_id,
                    "card_name": link.source_name,
                    "negated": link.negated,
                    "outcome": outcome,
                }
            )

        if self.event_bus is not None:
            self.event_bus.publish(
                GameEvent(
                    event_type="CHAIN_RESOLVED",
                    actor_id=state.active_player_id,
                    payload={"resolved_count": len(results), "results": results},
                )
            )
        return results