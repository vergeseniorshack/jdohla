# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from card_tcg_ia.core.events import EventBus
from card_tcg_ia.core.models import Card, GameState, PlayerState, Zone
from card_tcg_ia.plugins.generic import GenericTCGPlugin
from card_tcg_ia.core.engine import GameEngine


def test_engine_direct_and_monster_combat() -> None:
    plugin = GenericTCGPlugin()
    state = plugin.create_initial_state(game_id="combat-1")
    bus = EventBus()
    events = []
    bus.subscribe("DAMAGE_DEALT", events.append)

    attacker = Card(card_id="a1", name="Dragón", card_type="unit", atk=1800, defense=1200)
    defender = Card(card_id="d1", name="Goled", card_type="unit", atk=1200, defense=1000)

    state.players["p1"].zones["field"].cards.append(attacker)
    state.players["p2"].zones["field"].cards.append(defender)
    state.players["p2"].zones["graveyard"] = Zone(name="graveyard")

    engine = GameEngine(state=state, event_bus=bus)
    damage = engine.attack("p1", "a1", "p2", defender_card_id="d1")

    assert damage == 600
    assert state.players["p2"].resources["lp"] == 3400
    assert len(state.players["p2"].zones["field"].cards) == 0
    assert len(state.players["p2"].zones["graveyard"].cards) == 1
    assert len(events) == 1