# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
from card_tcg_ia.core.models import Card, GameState, PlayerState, Zone


def test_game_state_creation() -> None:
    card = Card(
        card_id="c-001",
        name="Dragón de Prueba",
        card_type="unit",
        attributes={"atk": 1800},
    )
    hand = Zone(name="hand", cards=[card])
    p1 = PlayerState(
        player_id="p1",
        name="Jugador 1",
        resources={"lp": 4000},
        zones={"hand": hand},
    )
    p2 = PlayerState(player_id="p2", name="Rival IA", resources={"lp": 4000})

    state = GameState(
        game_id="duel-1",
        active_player_id="p1",
        players={"p1": p1, "p2": p2},
    )

    assert state.turn == 1
    assert state.players["p1"].zones["hand"].cards[0].name == "Dragón de Prueba"