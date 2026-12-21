# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from card_tcg_ia.ai.strategist import HeuristicStrategist
from card_tcg_ia.core.models import Card
from card_tcg_ia.plugins.generic import GenericTCGPlugin


def test_strategist_suggests_attack_when_field_has_unit_and_hand_empty() -> None:
    plugin = GenericTCGPlugin()
    state = plugin.create_initial_state(game_id="strat-1")
    state.players["p1"].zones["field"].cards.append(
        Card(card_id="u1", name="Caballero", card_type="unit", atk=1600, defense=1000)
    )

    strategist = HeuristicStrategist()
    suggestion = strategist.suggest_move(state, "p1")

    assert suggestion.action_type == "ATTACK"
    assert suggestion.card_id == "u1"
    assert suggestion.target_id == "p2"