from pathlib import Path
from typing import Any

from card_tcg_ia.ai.narrator import AnimeNarrator
from card_tcg_ia.ai.strategist import HeuristicStrategist
from card_tcg_ia.core.events import EventBus
from card_tcg_ia.plugins import PokemonTCGPlugin, get_plugin
from card_tcg_ia.plugins.pokemon.catalog import PokemonCatalogClient
from card_tcg_ia.plugins.user_hub import PlayerHubService


def test_plugin_registry_resolves_duel_monsters_and_pokemon() -> None:
    ygo = get_plugin("duel_monsters")
    pkmn = get_plugin("pokemon")
    assert ygo.tcg_id == "duel_monsters"
    assert pkmn.tcg_id == "pokemon"


def test_narrator_and_strategist_drive_pokemon_battle_end_to_end() -> None:
    bus = EventBus()
    narrator = AnimeNarrator(bus)
    strategist = HeuristicStrategist()
    plugin = PokemonTCGPlugin(event_bus=bus)

    state = plugin.create_initial_state("pkmn-e2e", "Red", "Blue")
    state.phase = "main"
    p1 = state.players["p1"]
    p2 = state.players["p2"]

    pikachu = plugin.make_pokemon_card(
        "pika-1",
        "Pikachu",
        hp=70,
        pokemon_type="lightning",
        attacks=[{"name": "Impactrueno", "cost": ["lightning"], "damage": 60}],
    )
    raichu = plugin.make_pokemon_card(
        "rai-1",
        "Raichu",
        hp=130,
        pokemon_type="lightning",
        stage="stage_1",
        evolves_from="Pikachu",
        attacks=[{"name": "Rayo", "cost": ["lightning"], "damage": 120}],
    )
    squirtle = plugin.make_pokemon_card(
        "sq-1",
        "Squirtle",
        hp=70,
        pokemon_type="water",
        weakness="lightning",
    )
    energy = plugin.make_basic_energy("el-1", "lightning")

    p1.zones["hand"].cards.extend([pikachu, raichu, energy])
    p1.zones["prizes"].cards.append(plugin.make_basic_energy("pr-1", "lightning"))
    p1.resources["prizes_remaining"] = 1
    p2.zones["active"].cards.append(squirtle)

    # 1. Estratega sugiere bajar Básico al Puesto Activo vacío
    s1 = strategist.suggest_move(state, "p1")
    assert s1.action_type == "PLAY_BASIC"
    assert s1.target_id == "active"
    assert plugin.play_basic_pokemon(state, "p1", s1.card_id, to_zone="active") is True

    # 2. Estratega sugiere adjuntar Energía del turno a Pikachu
    s2 = strategist.suggest_move(state, "p1")
    assert s2.action_type == "ATTACH_ENERGY"
    assert plugin.attach_energy(state, "p1", s2.card_id, s2.target_id) is True

    # 3. Turno 3: Estratega prioriza evolucionar a Pikachu en Raichu y luego atacar
    state.turn = 3
    s3 = strategist.suggest_move(state, "p1")
    assert s3.action_type == "EVOLVE_POKEMON"
    assert plugin.evolve_pokemon(state, "p1", s3.card_id, s3.target_id) is True

    s4 = strategist.suggest_move(state, "p1")
    assert s4.action_type == "DECLARE_ATTACK"
    assert plugin.declare_attack(state, "p1", "p2", attack_index=0) == 240

    recorded_events = [line.event_type for line in narrator.history]
    assert "POKEMON_PLAYED" in recorded_events
    assert "ENERGY_ATTACHED" in recorded_events
    assert "POKEMON_EVOLVED" in recorded_events
    assert "POKEMON_ATTACKED" in recorded_events
    assert "POKEMON_KNOCKED_OUT" in recorded_events
    assert "PRIZE_TAKEN" in recorded_events
    assert "GAME_OVER" in recorded_events
    assert "Carta de Premio" in narrator.history[-1].body


def test_player_hub_supports_ptcg_live_deck_import_and_multi_tcg_stats(tmp_path: Path, monkeypatch: Any) -> None:
    pkmn_cat = PokemonCatalogClient(cache_dir=tmp_path / "pkmn_cat")
    hub = PlayerHubService(hub_dir=tmp_path / "hub", pokemon_catalog=pkmn_cat)

    ptcg_live_list = """
    Pokémon: 1
    4 Pikachu ex SVI 57

    Trainer: 1
    4 Research SVI 189

    Energy: 1
    52 Basic Lightning Energy SVE 4
    """

    deck = hub.import_decklist_text("Miraidon Box", ptcg_live_list, source="ptcg_live", tcg_id="pokemon")
    assert deck["tcg_id"] == "pokemon"
    assert deck["total_cards"] == 60
    assert deck["cards"][0] == {"name": "Pikachu ex", "qty": 4, "set_code": "SVI", "number": "57"}

    hub.record_match("Cynthia_PTCG", won=True, tcg_id="pokemon")
    hub.record_match("Kaiba_MD", won=False, tcg_id="duel_monsters")

    pkmn_stats = hub.get_player_stats(tcg_id="pokemon")
    assert pkmn_stats["total_matches"] == 1
    assert pkmn_stats["winrate_pct"] == 100.0
