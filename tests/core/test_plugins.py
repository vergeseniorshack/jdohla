# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from card_tcg_ia.core.engine import GameEngine
from card_tcg_ia.core.events import EventBus
from card_tcg_ia.core.models import Card
from card_tcg_ia.plugins.duel_monsters import DuelMonsterPlugin
from card_tcg_ia.plugins.generic import GenericTCGPlugin


def test_generic_plugin_initial_state_and_phases() -> None:
    plugin = GenericTCGPlugin()
    state = plugin.create_initial_state(game_id="match-1")

    assert state.tcg_id == "generic"
    assert state.players["p1"].resources["lp"] == 4000
    assert plugin.next_phase("draw") == "main"
    assert plugin.format_label("lp") == "Puntos de Vida"


def test_duel_monster_plugin_initial_state_and_phases() -> None:
    plugin = DuelMonsterPlugin()
    state = plugin.create_initial_state(game_id="dm-1")

    assert state.tcg_id == "duel_monsters"
    assert state.players["p1"].resources["lp"] == 8000
    assert plugin.next_phase("draw") == "standby"
    assert plugin.format_label("field") == "Zona de Monstruos"
    assert {"extra_deck", "graveyard", "banished"}.issubset(state.players["p1"].zones.keys())
    assert plugin.format_label("extra_deck") == "Deck Extra"
    assert plugin.format_label("graveyard") == "Cementerio"
    assert plugin.format_label("banished") == "Destierro"


def test_duel_monster_normal_and_tribute_summon_limit() -> None:
    plugin = DuelMonsterPlugin()
    bus = EventBus()
    events: list[str] = []
    bus.subscribe("MONSTER_SUMMONED", lambda e: events.append(e.event_type))

    state = plugin.create_initial_state(game_id="dm-2")
    state.phase = "main_1"

    fodder_1 = Card(card_id="f-1", name="Soldado de Roca", level=4, atk=1200, defense=1000)
    fodder_2 = Card(card_id="f-2", name="Guardián de Lava", level=4, atk=1400, defense=1200)
    boss = Card(card_id="b-1", name="Dragón Blanco", level=8, atk=3000, defense=2500)
    extra_normal = Card(card_id="n-2", name="Mago Aprendiz", level=2, atk=800, defense=600)

    state.players["p1"].zones["field"].cards.extend([fodder_1, fodder_2])
    state.players["p1"].zones["hand"].cards.extend([boss, extra_normal])

    assert plugin.required_tributes(fodder_1) == 0
    assert plugin.required_tributes(Card(card_id="m-5", name="Caballero Nivel 5", level=5)) == 1
    assert plugin.required_tributes(boss) == 2

    summoned = plugin.summon_monster(
        state=state,
        player_id="p1",
        card_id="b-1",
        tribute_card_ids=["f-1", "f-2"],
        position="ATK",
        event_bus=bus,
    )
    assert summoned is True
    assert [c.card_id for c in state.players["p1"].zones["field"].cards] == ["b-1"]
    assert [c.card_id for c in state.players["p1"].zones["graveyard"].cards] == ["f-1", "f-2"]
    assert events == ["MONSTER_SUMMONED"]

    # Límite de 1 Invocación Normal/Avanzada por turno
    assert plugin.summon_monster(state=state, player_id="p1", card_id="n-2") is False


def test_defense_position_and_zero_lp_game_over() -> None:
    plugin = DuelMonsterPlugin()
    bus = EventBus()
    emitted: list[str] = []
    bus.subscribe("GAME_OVER", lambda e: emitted.append(e.event_type))

    state = plugin.create_initial_state(game_id="dm-3")
    state.phase = "battle"
    state.players["p2"].resources["lp"] = 1000

    attacker = Card(card_id="a-1", name="Cazador del Alba", atk=1800, defense=1200, position="ATK")
    defender = Card(card_id="d-1", name="Muralla de Piedra", atk=500, defense=2200, position="DEF")
    state.players["p1"].zones["field"].cards.append(attacker)
    state.players["p2"].zones["field"].cards.append(defender)

    engine = GameEngine(state=state, event_bus=bus)
    dmg_vs_def = engine.attack("p1", "a-1", "p2", "d-1")
    assert dmg_vs_def == 0
    assert state.players["p1"].resources["lp"] == 8000
    assert state.players["p2"].resources["lp"] == 1000
    assert [c.card_id for c in state.players["p2"].zones["field"].cards] == ["d-1"]
    assert engine.game_over is False

    # Quitar al defensor y hacer ataque directo para llevar LP a 0
    state.players["p2"].zones["field"].cards.clear()
    dmg_direct = engine.attack("p1", "a-1", "p2")
    assert dmg_direct == 1800
    assert state.players["p2"].resources["lp"] == 0
    assert engine.game_over is True
    assert engine.winner_id == "p1"
    assert emitted == ["GAME_OVER"]


def test_ritual_and_extra_deck_summons() -> None:
    plugin = DuelMonsterPlugin()
    state = plugin.create_initial_state(game_id="dm-4")
    state.phase = "main_1"

    ritual_tribute = Card(card_id="rt-1", name="Ofrenda Ritual", level=7, atk=2000, defense=1500)
    ritual_monster = Card(card_id="r-1", name="Paladín del Caos", level=7, atk=2600, defense=2100)
    state.players["p1"].zones["hand"].cards.extend([ritual_tribute, ritual_monster])

    assert plugin.summon_ritual(state, "p1", "r-1", ["rt-1"]) is True
    assert any(c.card_id == "r-1" for c in state.players["p1"].zones["field"].cards)

    mat_a = Card(card_id="m-a", name="Material A", level=4, atk=1500, defense=1000)
    mat_b = Card(card_id="m-b", name="Material B", level=4, atk=1600, defense=1000)
    state.players["p1"].zones["field"].cards.extend([mat_a, mat_b])

    fusion_card = Card(card_id="fus-1", name="Dragón Fusión", level=8, atk=2800, defense=2000)
    synchro_card = Card(card_id="syn-1", name="Dragón Sincronía", level=8, atk=2500, defense=2000)
    xyz_card = Card(card_id="xyz-1", name="Caballero Xyz", rank=4, atk=2400, defense=1800)
    link_card = Card(card_id="lnk-1", name="Enlace Supremo", link_rating=2, atk=2300)
    pend_card = Card(
        card_id="pnd-1",
        name="Hechicero Péndulo",
        level=4,
        atk=1850,
        defense=1200,
        metadata={"scale_min": 1, "scale_max": 8},
    )
    state.players["p1"].zones["extra_deck"].cards.extend(
        [fusion_card, synchro_card, xyz_card, link_card, pend_card]
    )

    # Fusión (4 + 4 = 8)
    assert plugin.summon_extra_deck(state, "p1", "fus-1", ["m-a", "m-b"], summon_type="fusion_summon") is True

    # Sincronía (4 + 4 = 8)
    m_s1 = Card(card_id="s-1", name="Cantante", level=4, atk=1200, defense=800)
    m_s2 = Card(card_id="s-2", name="No Cantante", level=4, atk=1400, defense=1000)
    state.players["p1"].zones["field"].cards.extend([m_s1, m_s2])
    assert plugin.summon_extra_deck(state, "p1", "syn-1", ["s-1", "s-2"], summon_type="synchro_summon") is True

    # Xyz (dos monstruos nivel 4 para rango 4)
    m_x1 = Card(card_id="x-1", name="Pieza Xyz 1", level=4, atk=1000, defense=1000)
    m_x2 = Card(card_id="x-2", name="Pieza Xyz 2", level=4, atk=1000, defense=1000)
    state.players["p1"].zones["field"].cards.extend([m_x1, m_x2])
    assert plugin.summon_extra_deck(state, "p1", "xyz-1", ["x-1", "x-2"], summon_type="xyz_summon") is True

    # Enlace (link_rating 2)
    m_l1 = Card(card_id="l-1", name="Enlace 1", level=2, atk=900, defense=500)
    m_l2 = Card(card_id="l-2", name="Enlace 2", level=2, atk=900, defense=500)
    state.players["p1"].zones["field"].cards.extend([m_l1, m_l2])
    assert plugin.summon_extra_deck(state, "p1", "lnk-1", ["l-1", "l-2"], summon_type="link_summon") is True

    # Péndulo (nivel 4 dentro de escalas 1 y 8)
    m_p1 = Card(card_id="p-1", name="Ancla Péndulo", level=2, atk=700, defense=700)
    state.players["p1"].zones["field"].cards.append(m_p1)
    assert plugin.summon_extra_deck(state, "p1", "pnd-1", ["p-1"], summon_type="pendulum_summon") is True