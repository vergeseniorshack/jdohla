# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
﻿from card_tcg_ia.ai.narrator import AnimeNarrator
from card_tcg_ia.core.engine import GameEngine
from card_tcg_ia.core.events import EventBus
from card_tcg_ia.core.models import Card
from card_tcg_ia.plugins.duel_monsters import DuelMonsterPlugin


def test_tokens_vanish_and_egyptian_god_summon_and_effect() -> None:
    bus = EventBus()
    narrator = AnimeNarrator(bus)
    plugin = DuelMonsterPlugin(event_bus=bus)
    state = plugin.create_initial_state("ygo-gods-1")
    state.phase = "main_1"

    # Crear 3 fichas (Tokens) para tributarlas por un Dios Egipcio
    assert plugin.create_token(state, "p1", "tok1", name="Ficha Oveja 1", event_bus=bus)
    assert plugin.create_token(state, "p1", "tok2", name="Ficha Oveja 2", event_bus=bus)
    assert plugin.create_token(state, "p1", "tok3", name="Ficha Oveja 3", event_bus=bus)
    assert len(state.players["p1"].zones["field"].cards) == 3

    ra = Card(
        card_id="god_ra",
        name="El Dragón Alado de Ra",
        card_type="monster",
        card_subtype="ra",
        level=10,
        atk=0,
        defense=0,
    )
    state.players["p1"].zones["hand"].cards.append(ra)

    # Invocar a Ra tributando las 3 fichas
    ok = plugin.summon_or_activate_egyptian_god(
        state=state,
        player_id="p1",
        god_card_id="god_ra",
        tribute_card_ids=["tok1", "tok2", "tok3"],
        effect_mode="summon",
        event_bus=bus,
    )
    assert ok is True
    # Las fichas NO deben ir al cementerio
    assert len(state.players["p1"].zones["graveyard"].cards) == 0
    assert len(state.players["p1"].zones["field"].cards) == 1

    # Efecto de Ra: pagar LP hasta quedar en 1 LP (paga 7900 de 8000)
    ok_eff = plugin.summon_or_activate_egyptian_god(
        state=state,
        player_id="p1",
        god_card_id="god_ra",
        effect_mode="lp_to_atk",
        lp_cost=7999,
        event_bus=bus,
    )
    assert ok_eff is True
    assert state.players["p1"].resources["lp"] == 1
    assert state.players["p1"].zones["field"].cards[0].atk == 7999
    assert any(line.event_type == "EGYPTIAN_GOD_EFFECT" for line in narrator.history)


def test_token_destroyed_in_combat_does_not_go_to_graveyard() -> None:
    bus = EventBus()
    plugin = DuelMonsterPlugin(event_bus=bus)
    state = plugin.create_initial_state("ygo-tok-combat")
    engine = GameEngine(state=state, event_bus=bus)

    attacker = Card(card_id="m1", name="Ciber Dragón", card_type="monster", atk=2100, defense=1600)
    state.players["p1"].zones["field"].cards.append(attacker)
    plugin.create_token(state, "p2", "tok_def", name="Ficha Kuriboh", atk=300, defense=200, position="ATK")

    dmg = engine.attack("p1", "m1", "p2", defender_card_id="tok_def")
    assert dmg == 1800
    assert len(state.players["p2"].zones["field"].cards) == 0
    assert len(state.players["p2"].zones["graveyard"].cards) == 0


def test_chain_lifo_spell_speed_and_negation() -> None:
    bus = EventBus()
    narrator = AnimeNarrator(bus)
    plugin = DuelMonsterPlugin(event_bus=bus)
    state = plugin.create_initial_state("ygo-chain-1")

    execution_order: list[str] = []

    # Eslabón 1: Mágica Normal (Spell Speed 1)
    l1 = plugin.chains.add_link(
        state=state,
        player_id="p1",
        source_id="c1",
        source_name="Olla de la Codicia",
        spell_speed=1,
        resolver=lambda st, lnk: execution_order.append(lnk.source_name),
    )
    assert l1 is not None

    # No se puede encadenar otra Spell Speed 1 si la regla exige respuesta rápida, pero sí Speed 2 y 3
    l2 = plugin.chains.add_link(
        state=state,
        player_id="p2",
        source_id="c2",
        source_name="Tifón del Espacio Místico",
        spell_speed=2,
        resolver=lambda st, lnk: execution_order.append(lnk.source_name),
    )
    assert l2 is not None

    # Eslabón 3: Trampa de Contraefecto (Spell Speed 3) que niega el Eslabón 1
    def negate_first(st, lnk):
        execution_order.append(lnk.source_name)
        plugin.chains.negate_link(1)

    l3 = plugin.chains.add_link(
        state=state,
        player_id="p2",
        source_id="c3",
        source_name="Juicio Solemne",
        spell_speed=3,
        resolver=negate_first,
    )
    assert l3 is not None

    # Una carta Spell Speed 2 NO puede encadenarse a una Spell Speed 3
    invalid = plugin.chains.add_link(
        state=state,
        player_id="p1",
        source_id="c4",
        source_name="Lanza Prohibida",
        spell_speed=2,
    )
    assert invalid is None

    results = plugin.chains.resolve_chain(state)
    assert len(results) == 3
    # Orden LIFO: se ejecuta Juicio Solemne (3), luego Tifón (2), y Olla (1) queda negada
    assert execution_order == ["Juicio Solemne", "Tifón del Espacio Místico"]
    assert results[-1]["negated"] is True
    assert any(line.headline == "¡RESOLUCIÓN DE CADENA!" for line in narrator.history)


def test_advanced_pendulum_xyz_position_and_card_effects() -> None:
    bus = EventBus()
    narrator = AnimeNarrator(bus)
    plugin = DuelMonsterPlugin(event_bus=bus)
    state = plugin.create_initial_state("ygo-adv-1")
    state.phase = "main_1"

    # 1. Escalas de Péndulo (1 y 8 -> permite niveles 2 a 7)
    p_left = Card(card_id="pl", name="Mago Mirada Estelar", card_type="monster", level=5, metadata={"pendulum_scale": 1})
    p_right = Card(card_id="pr", name="Mago Mirada Tiempo", card_type="monster", level=3, metadata={"pendulum_scale": 8})
    state.players["p1"].zones["hand"].cards.extend([p_left, p_right])

    assert plugin.advanced.set_pendulum_scale(state, "p1", "pl", side="left", event_bus=bus)
    assert plugin.advanced.set_pendulum_scale(state, "p1", "pr", side="right", event_bus=bus)
    assert plugin.advanced.get_pendulum_summon_range(state.players["p1"]) == (2, 7)

    lv7 = Card(card_id="odd", name="Dragón Péndulo de Ojos Anómalos", card_type="monster", level=7, atk=2500)
    assert plugin.advanced.can_pendulum_summon_card(state.players["p1"], lv7) is True

    # 2. Xyz: acoplar y desacoplar materiales hacia el cementerio
    utopia = Card(card_id="xyz1", name="Número 39: Utopía", card_type="monster", rank=4, atk=2500)
    mat1 = Card(card_id="mat1", name="Guerrero Gagaga", card_type="monster", level=4)
    plugin.advanced.attach_xyz_materials(utopia, [mat1])
    state.players["p1"].zones["field"].cards.append(utopia)

    detached = plugin.advanced.detach_xyz_material(state, "p1", "xyz1", event_bus=bus)
    assert detached is not None and detached["card_id"] == "mat1"
    assert len(state.players["p1"].zones["graveyard"].cards) == 1

    # 3. Cambio de posición de batalla
    assert plugin.advanced.change_battle_position(state, "p1", "xyz1", "DEF", event_bus=bus) is True
    assert utopia.position == "DEF"
    # Segundo cambio en el mismo turno debe fallar
    assert plugin.advanced.change_battle_position(state, "p1", "xyz1", "ATK", event_bus=bus) is False

    # 4. Registro de efectos de cartas (robar 2 cartas)
    state.players["p1"].zones["deck"].cards.extend(
        [
            Card(card_id="d1", name="Mago Oscuro", card_type="monster", atk=2500),
            Card(card_id="d2", name="Chica Maga Oscura", card_type="monster", atk=2000),
        ]
    )
    pot = Card(card_id="pot1", name="Olla de la Codicia", card_type="spell", metadata={"effect_key": "draw_cards", "draw_count": 2})
    assert plugin.effects.execute(state, "p1", pot, event_bus=bus) is True
    assert len(state.players["p1"].zones["hand"].cards) == 2

    headlines = {line.headline for line in narrator.history}
    assert "¡MATERIAL XYZ DESACOPLADO!" in headlines
    assert "¡CAMBIO A POSICIÓN DEF!" in headlines
    assert "¡EFECTO RESUELTO!" in headlines

from card_tcg_ia.core.models import Card

def test_duel_monsters_trap_same_turn_and_battle_damage():
    plugin = DuelMonsterPlugin()
    state = plugin.create_initial_state("duel-rules-1", "Yugi", "Kaiba")
    state.phase = "main_1"

    trap = Card(card_id="t1", name="Mirror Force", card_type="trap", card_subtype="normal")
    state.players["p1"].zones["hand"].cards.append(trap)
    assert plugin.set_card(state, "p1", "t1") is True
    assert plugin.can_activate_spell_trap(state, "p1", trap, "spell_trap_zone") is False

    state.turn = 2
    state.phase = "battle"
    atk_mon = Card(card_id="m1", name="Dark Magician", card_type="monster", atk=2500, defense=2100, position="ATK")
    def_mon = Card(card_id="m2", name="Mystic Clown", card_type="monster", atk=1500, defense=1000, position="ATK")
    state.players["p1"].zones["field"].cards.append(atk_mon)
    state.players["p2"].zones["field"].cards.append(def_mon)

    res = plugin.attack_monster(state, "p1", "m1", "p2", "m2")
    assert res["ok"] is True
    assert res["lp_damage"] == 1000
    assert state.players["p2"].resources["lp"] == 7000
    assert "m2" in res["destroyed_ids"]
