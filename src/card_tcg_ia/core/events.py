# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from collections import defaultdict
from collections.abc import Callable
from typing import Any
from pydantic import BaseModel, Field


class GameEvent(BaseModel):
    """Evento emitido por el motor durante una partida."""

    event_type: str
    actor_id: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)


EventHandler = Callable[[GameEvent], None]


class EventBus:
    """Permite suscribir oyentes y publicar eventos de juego."""

    def __init__(self) -> None:
        self._subscribers: dict[str, list[EventHandler]] = defaultdict(list)

    def subscribe(self, event_type: str, handler: EventHandler) -> None:
        self._subscribers[event_type].append(handler)

    def publish(self, event: GameEvent) -> None:
        for handler in self._subscribers.get(event.event_type, []):
            handler(event)