from card_tcg_ia.core.events import EventBus
from card_tcg_ia.plugins.pokemon import PokemonTCGPlugin


def test_pokemon_initial_state_and_phases() -> None:
    plugin = PokemonTCGPlugin()
    state = plugin.create_initial_state("pkmn-001", "Ash", "Gary")

    assert state.tcg_id == "pokemon"
    assert state.phase == "draw"
    assert set(state.players["p1"].zones.keys()) == {
        "deck",
        "hand",
        "active",
        "bench",
        "prizes",
        "discard",
        "stadium",
        "lost_zone",
    }
    assert state.players["p1"].resources["prizes_remaining"] == 6
    assert plugin.next_phase("draw") == "main"
    assert plugin.next_phase("main") == "attack"
    assert plugin.next_phase("attack") == "end"
    assert plugin.next_phase("end") == "draw"
    assert plugin.format_label("bench") == "Banca"


def test_pokemon_opening_mulligan_and_valid_setup() -> None:
    bus = EventBus()
    events = []
    bus.subscribe("MULLIGAN_DECLARED", lambda e: events.append(e.event_type))
    bus.subscribe("OPENING_SETUP_READY", lambda e: events.append(e.event_type))

    plugin = PokemonTCGPlugin(event_bus=bus)
    state = plugin.create_initial_state("pkmn-setup")
    p1 = state.players["p1"]

    # Solo energías: debe provocar Mulligan
    p1.zones["deck"].cards = [
        plugin.make_basic_energy(f"e-{i}", "fire") for i in range(15)
    ]
    assert plugin.draw_opening_hand_and_prizes(state, "p1") is False
    assert p1.resources["mulligans"] == 1
    assert len(p1.zones["hand"].cards) == 0

    # Insertamos un Pokémon Básico al tope del mazo
    charmander = plugin.make_pokemon_card("pk-1", "Charmander", hp=70, pokemon_type="fire")
    p1.zones["deck"].cards.insert(0, charmander)

    assert plugin.draw_opening_hand_and_prizes(state, "p1") is True
    assert len(p1.zones["hand"].cards) == 7
    assert len(p1.zones["prizes"].cards) == 6
    assert events == ["MULLIGAN_DECLARED", "OPENING_SETUP_READY"]


def test_pokemon_energy_limit_evolution_and_retreat() -> None:
    plugin = PokemonTCGPlugin()
    state = plugin.create_initial_state("pkmn-play")
    state.phase = "main"
    p1 = state.players["p1"]

    pikachu = plugin.make_pokemon_card("pika-1", "Pikachu", hp=60, pokemon_type="lightning", retreat_cost=1)
    eevee = plugin.make_pokemon_card("eev-1", "Eevee", hp=50, pokemon_type="colorless")
    raichu = plugin.make_pokemon_card(
        "rai-1",
        "Raichu",
        hp=120,
        pokemon_type="lightning",
        stage="stage_1",
        evolves_from="Pikachu",
    )
    e1 = plugin.make_basic_energy("en-1", "lightning")
    e2 = plugin.make_basic_energy("en-2", "lightning")

    p1.zones["hand"].cards.extend([pikachu, eevee, raichu, e1, e2])

    assert plugin.play_basic_pokemon(state, "p1", "pika-1") is True
    assert plugin.play_basic_pokemon(state, "p1", "eev-1") is True
    assert p1.zones["active"].cards[0].name == "Pikachu"
    assert p1.zones["bench"].cards[0].name == "Eevee"

    # Solo 1 energía permitida en el mismo turno
    assert plugin.attach_energy(state, "p1", "en-1", "pika-1") is True
    assert plugin.attach_energy(state, "p1", "en-2", "pika-1") is False

    # No puede evolucionar el mismo turno en que fue jugado ni en turno 1
    assert plugin.evolve_pokemon(state, "p1", "rai-1", "pika-1") is False

    # Avanzamos al turno 3 (segundo turno de p1): ya puede evolucionar y retirar
    state.turn = 3
    assert plugin.evolve_pokemon(state, "p1", "rai-1", "pika-1") is True
    assert p1.zones["active"].cards[0].name == "Raichu"
    assert len(p1.zones["active"].cards[0].metadata["attached_energies"]) == 1

    # Retirar a Raichu (heredó 1 energía y retreat_cost por defecto es 1) por Eevee
    assert plugin.retreat_active(state, "p1", "eev-1") is True
    assert p1.zones["active"].cards[0].name == "Eevee"
    assert len(p1.zones["discard"].cards) == 1


def test_pokemon_attack_weakness_knockout_and_prize() -> None:
    bus = EventBus()
    captured = []
    bus.subscribe("POKEMON_KNOCKED_OUT", lambda e: captured.append(e.event_type))
    bus.subscribe("PRIZE_TAKEN", lambda e: captured.append(e.event_type))
    bus.subscribe("GAME_OVER", lambda e: captured.append(e.payload["reason"]))

    plugin = PokemonTCGPlugin(event_bus=bus)
    state = plugin.create_initial_state("pkmn-battle")
    p1 = state.players["p1"]
    p2 = state.players["p2"]

    charmander = plugin.make_pokemon_card(
        "char-1",
        "Charmander",
        hp=70,
        pokemon_type="fire",
        attacks=[{"name": "Ascuas", "cost": ["fire"], "damage": 40}],
    )
    bulbasaur = plugin.make_pokemon_card(
        "bulb-1",
        "Bulbasaur",
        hp=70,
        pokemon_type="grass",
        weakness="fire",
    )
    fire_energy = plugin.make_basic_energy("fe-1", "fire")
    prize_dummy = plugin.make_basic_energy("pr-1", "fire")

    p1.zones["hand"].cards.extend([charmander, fire_energy])
    p1.zones["prizes"].cards.append(prize_dummy)
    p1.resources["prizes_remaining"] = 1

    p2.zones["active"].cards.append(bulbasaur)

    state.phase = "main"
    assert plugin.play_basic_pokemon(state, "p1", "char-1", to_zone="active") is True
    assert plugin.attach_energy(state, "p1", "fe-1", "char-1") is True

    # En turno 1 no se permite atacar
    assert plugin.declare_attack(state, "p1", "p2", attack_index=0) == 0

    # Turno 3 de p1: 40 base * 2 por debilidad a Fuego = 80 de daño -> KO a Bulbasaur (70 HP)
    state.turn = 3
    dmg = plugin.declare_attack(state, "p1", "p2", attack_index=0)
    assert dmg == 80
    assert len(p2.zones["active"].cards) == 0
    assert p1.resources["prizes_remaining"] == 0
    assert "POKEMON_KNOCKED_OUT" in captured
    assert "PRIZE_TAKEN" in captured
    assert "all_prizes_taken" in captured


def test_pokemon_trainers_item_supporter_stadium_and_tool() -> None:
    plugin = PokemonTCGPlugin()
    state = plugin.create_initial_state("pkmn-trainers")
    state.phase = "main"
    p1 = state.players["p1"]
    p2 = state.players["p2"]

    pika = plugin.make_pokemon_card("pika-t", "Pikachu", hp=60, pokemon_type="lightning")
    pika.metadata["damage"] = 30
    p1.zones["active"].cards.append(pika)

    p1.zones["deck"].cards = [plugin.make_basic_energy(f"de-{i}", "lightning") for i in range(10)]

    potion = plugin.make_trainer_card("tr-pot", "Poción", trainer_subtype="item", effect="heal", amount=30)
    research_1 = plugin.make_trainer_card(
        "tr-prof-1", "Investigación de Profesores", trainer_subtype="supporter", effect="discard_hand_draw", amount=4
    )
    research_2 = plugin.make_trainer_card(
        "tr-prof-2", "Investigación de Profesores", trainer_subtype="supporter", effect="discard_hand_draw", amount=4
    )
    cape = plugin.make_trainer_card(
        "tr-cape", "Capa de Valentía", trainer_subtype="tool", hp_bonus=50, attack_bonus=10
    )
    stadium_p1 = plugin.make_trainer_card(
        "st-1", "Cancha de Playa", trainer_subtype="stadium", boost_type="lightning", attack_bonus=10
    )
    stadium_dup = plugin.make_trainer_card("st-dup", "Cancha de Playa", trainer_subtype="stadium")
    stadium_p2 = plugin.make_trainer_card("st-2", " Cuenca de Magma", trainer_subtype="stadium")

    p1.zones["hand"].cards.extend([potion, research_1, research_2, cape, stadium_p1, stadium_dup])
    p2.zones["hand"].cards.append(stadium_p2)

    # Item cura 30 de daño en turno 1 sin restricción
    assert plugin.play_trainer(state, "p1", "tr-pot", target_pokemon_id="pika-t") is True
    assert pika.metadata["damage"] == 0

    # Tool se adjunta una sola vez por Pokémon
    assert plugin.play_trainer(state, "p1", "tr-cape", target_pokemon_id="pika-t") is True
    assert pika.metadata["attached_tool"]["name"] == "Capa de Valentía"

    # Supporter prohibido en turno 1
    assert plugin.play_trainer(state, "p1", "tr-prof-1") is False

    # Stadium entra en juego, pero no permite jugar otro el mismo turno ni con el mismo nombre
    assert plugin.play_trainer(state, "p1", "st-1") is True
    assert len(p1.zones["stadium"].cards) == 1

    # Turno 2 (turno de p2): reemplaza el estadio de p1 y el anterior va a descartes de p1
    state.turn = 2
    state.active_player_id = "p2"
    assert plugin.play_trainer(state, "p2", "st-2") is True
    assert len(p1.zones["stadium"].cards) == 0
    assert len(p2.zones["stadium"].cards) == 1

    # Turno 3 (p1): usa Supporter (descarta mano restante y roba 4), y no puede jugar un 2do Supporter
    state.turn = 3
    state.active_player_id = "p1"
    assert plugin.play_trainer(state, "p1", "tr-prof-1") is True
    assert len(p1.zones["hand"].cards) == 4
    p1.zones["hand"].cards.append(research_2)
    assert plugin.play_trainer(state, "p1", "tr-prof-2") is False


def test_pokemon_abilities_special_conditions_and_rule_box_multi_prizes() -> None:
    plugin = PokemonTCGPlugin()
    state = plugin.create_initial_state("pkmn-ex-conds")
    state.turn = 2
    state.phase = "main"
    state.active_player_id = "p1"
    p1 = state.players["p1"]
    p2 = state.players["p2"]

    charizard_ex = plugin.make_pokemon_card(
        "zard-ex",
        "Charizard ex",
        hp=330,
        pokemon_type="fire",
        prize_value=2,
        rule_box="ex",
        abilities=[{"name": "Reino Infernal", "effect": "draw", "amount": 2}],
        attacks=[{"name": "Vórtice Ardiente", "cost": ["fire"], "damage": 180, "inflict_condition": "burned"}],
    )
    mewtwo_ex = plugin.make_pokemon_card(
        "mew2-ex",
        "Mewtwo ex",
        hp=180,
        pokemon_type="psychic",
        prize_value=2,
        rule_box="ex",
    )
    backup_mon = plugin.make_pokemon_card("bkp-1", "Ralts", hp=60, pokemon_type="psychic")

    p1.zones["active"].cards.append(charizard_ex)
    p1.zones["deck"].cards = [plugin.make_basic_energy(f"fe-{i}", "fire") for i in range(5)]
    p1.zones["prizes"].cards = [plugin.make_basic_energy(f"pz-{i}", "fire") for i in range(6)]
    p1.resources["prizes_remaining"] = 6

    p2.zones["active"].cards.append(mewtwo_ex)
    p2.zones["bench"].cards.append(backup_mon)

    # Habilidad roba 2 cartas y no se puede repetir en el mismo turno
    assert plugin.use_ability(state, "p1", "zard-ex", ability_index=0) is True
    assert len(p1.zones["hand"].cards) == 2
    assert plugin.use_ability(state, "p1", "zard-ex", ability_index=0) is False

    # Adjuntar energía robada
    energy_id = p1.zones["hand"].cards[0].card_id
    assert plugin.attach_energy(state, "p1", energy_id, "zard-ex") is True

    # Si Charizard ex está Confundido y falla moneda (coin_flip=False), se hace 30 de daño y no golpea
    charizard_ex.metadata["special_conditions"] = ["confused"]
    assert plugin.declare_attack(state, "p1", "p2", attack_index=0, coin_flip=False) == 0
    assert charizard_ex.metadata["damage"] == 30

    # Si acierta moneda (coin_flip=True), pega 180 -> KO a Mewtwo ex (prize_value=2) -> toma 2 premios
    state.phase = "main"
    assert plugin.declare_attack(state, "p1", "p2", attack_index=0, coin_flip=True) == 180
    assert p1.resources["prizes_remaining"] == 4
    assert p2.zones["active"].cards[0].name == "Ralts"

    # Chequeo Pokémon: Veneno + Quemadura con moneda Cara cura Quemadura pero deja Veneno
    ralts = p2.zones["active"].cards[0]
    ralts.metadata["special_conditions"] = ["burned", "poisoned"]
    plugin.apply_pokemon_checkup(state, coin_flip=True)
    assert ralts.metadata["damage"] == 30
    assert ralts.metadata["special_conditions"] == ["poisoned"]


def test_pokemon_check_victory_and_advance_turn() -> None:
    plugin = PokemonTCGPlugin(prize_count=6)
    state = plugin.create_initial_state("poke-rules-1", "Ash", "Misty")
    state.phase = "main"

    active_p1 = plugin.make_pokemon_card("p1-act", "Pikachu", hp=60, pokemon_type="lightning")
    bench_p1 = plugin.make_pokemon_card("p1-ben", "Raichu", hp=90, pokemon_type="lightning")
    active_p2 = plugin.make_pokemon_card("p2-act", "Staryu", hp=60, pokemon_type="water")
    bench_p2 = plugin.make_pokemon_card("p2-ben", "Goldeen", hp=60, pokemon_type="water")

    state.players["p1"].zones["active"].cards.append(active_p1)
    state.players["p1"].zones["bench"].cards.append(bench_p1)
    state.players["p2"].zones["active"].cards.append(active_p2)
    state.players["p2"].zones["bench"].cards.append(bench_p2)

    for i in range(6):
        state.players["p1"].zones["prizes"].cards.append(
            plugin.make_basic_energy(f"pz1-{i}", "lightning")
        )
        state.players["p2"].zones["prizes"].cards.append(
            plugin.make_basic_energy(f"pz2-{i}", "water")
        )

    for i in range(10):
        state.players["p1"].zones["deck"].cards.append(
            plugin.make_basic_energy(f"dk1-{i}", "lightning")
        )
        state.players["p2"].zones["deck"].cards.append(
            plugin.make_basic_energy(f"dk2-{i}", "water")
        )

    winner, reason = plugin.check_victory(state)
    assert winner is None
    assert reason is None

    state.players["p1"].zones["prizes"].cards.clear()
    winner, reason = plugin.check_victory(state)
    assert winner is not None
    assert winner.player_id == "p1"
    assert reason == "all_prizes_taken"

    plugin.advance_turn(state, coin_flip=True)
    assert state.turn == 2
    assert state.active_player_id == "p2"
    assert state.phase == "draw"