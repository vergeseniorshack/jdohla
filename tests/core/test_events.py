# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from card_tcg_ia.core.events import EventBus, GameEvent


def test_event_bus_delivers_matching_event() -> None:
    bus = EventBus()
    received: list[str] = []

    bus.subscribe("CARD_PLAYED", lambda ev: received.append(ev.payload["card_name"]))
    bus.publish(
        GameEvent(
            event_type="CARD_PLAYED",
            actor_id="p1",
            payload={"card_name": "Dragón de Prueba"},
        )
    )
    bus.publish(GameEvent(event_type="TURN_ENDED", actor_id="p1"))

    assert received == ["Dragón de Prueba"]