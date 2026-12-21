# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from card_tcg_ia.ai.narrator import AnimeNarrator
from card_tcg_ia.core.engine import GameEngine
from card_tcg_ia.core.events import EventBus
from card_tcg_ia.core.models import Card, GameState, PlayerState, Zone


def test_narrator_captures_engine_events_in_anime_style() -> None:
    bus = EventBus()
    narrator = AnimeNarrator(event_bus=bus)

    c1 = Card(card_id="c1", name="Fénix de Ceniza", card_type="unit")
    p1 = PlayerState(
        player_id="p1",
        name="Akira",
        zones={
            "deck": Zone(name="deck", cards=[c1]),
            "hand": Zone(name="hand", cards=[]),
            "field": Zone(name="field", cards=[]),
        },
    )
    p2 = PlayerState(
        player_id="p2",
        name="Kuro",
        zones={
            "deck": Zone(name="deck", cards=[]),
            "hand": Zone(name="hand", cards=[]),
            "field": Zone(name="field", cards=[]),
        },
    )
    state = GameState(game_id="duel-anime-1", active_player_id="p1", players={"p1": p1, "p2": p2})
    engine = GameEngine(state=state, event_bus=bus)

    engine.draw_card("p1")
    engine.play_card("p1", "c1")

    assert len(narrator.history) == 2
    assert "Fénix de Ceniza" in narrator.history[0].body
    assert "Fénix de Ceniza" in narrator.history[1].body
    assert narrator.history[1].tags == ["jugada", "impacto"]