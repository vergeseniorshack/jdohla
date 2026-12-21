# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import json
from pathlib import Path

from card_tcg_ia.ai.narrator import AnimeNarrator
from card_tcg_ia.ai.strategist import HeuristicStrategist
from card_tcg_ia.core.events import EventBus
from card_tcg_ia.core.models import Card, GameState, PlayerState
from card_tcg_ia.plugins import MagicPlugin, get_plugin
from card_tcg_ia.plugins.magic.catalog import MagicCatalogClient
from card_tcg_ia.plugins.magic.plugin import StackItem
from card_tcg_ia.plugins.magic.rules_and_decks import (
    get_starting_life_for_format,
    validate_magic_deck,
)


def _make_two_player_state(starting_life: int = 20) -> GameState:
    return GameState(
        game_id="magic",
        tcg_id="magic",
        turn=1,
        active_player_id="p1",
        phase="beginning",
        players={
            "p1": PlayerState(
                player_id="p1",
                name="Jugador 1",
                resources={"life": starting_life},
            ),
            "p2": PlayerState(
                player_id="p2",
                name="Jugador 2",
                resources={"life": starting_life},
            ),
        },
    )


def test_plugin_registration_and_setup() -> None:
    plugin = get_plugin("magic")
    assert isinstance(plugin, MagicPlugin)
    assert plugin.game_id == "magic"

    bus = EventBus()
    state = _make_two_player_state(starting_life=20)
    plugin.setup_game(state, event_bus=bus)

    for player in state.players.values():
        assert player.resources["life"] == 20
        for zone in ("library", "hand", "battlefield", "graveyard", "exile", "stack", "command"):
            assert zone in player.zones


def test_mana_pool_and_phase_reset() -> None:
    plugin = MagicPlugin()
    state = _make_two_player_state()
    plugin.setup_game(state)

    pool = plugin.add_mana("p1", {"R": 2, "G": 1})
    assert pool["R"] == 2
    assert pool["G"] == 1

    plugin.advance_phase(state)
    assert plugin.mana_pools["p1"]["R"] == 0
    assert plugin.mana_pools["p1"]["G"] == 0


def test_stack_lifo_and_land_limit() -> None:
    plugin = MagicPlugin()
    state = _make_two_player_state()
    plugin.setup_game(state)
    state.phase = "precombat_main"

    assert plugin.can_play_land("p1", state.phase) is True
    plugin.lands_played_this_turn["p1"] = 1
    assert plugin.can_play_land("p1", state.phase) is False

    plugin.push_to_stack(
        StackItem(item_id="1", controller_id="p1", source_card_id="c1", kind="spell", name="Lightning Bolt")
    )
    plugin.push_to_stack(
        StackItem(item_id="2", controller_id="p2", source_card_id="c2", kind="spell", name="Counterspell")
    )

    first_resolved = plugin.resolve_top_stack_item()
    second_resolved = plugin.resolve_top_stack_item()
    assert first_resolved is not None and first_resolved.name == "Counterspell"
    assert second_resolved is not None and second_resolved.name == "Lightning Bolt"
    assert plugin.resolve_top_stack_item() is None


def test_deck_validation_standard_and_commander() -> None:
    standard_deck = ["Lightning Bolt"] * 4 + ["Mountain"] * 56
    res_std = validate_magic_deck(standard_deck, format_name="standard", sideboard=["Pyroblast"] * 3)
    assert res_std.valid is True
    assert res_std.main_count == 60
    assert res_std.sideboard_count == 3

    commander_main = [f"Card {i}" for i in range(60)] + ["Plains"] * 39
    res_cmd = validate_magic_deck(
        commander_main,
        format_name="commander",
        commanders=["Atraxa, Praetors' Voice"],
        commander_color_identity={"W", "U", "B", "G"},
        card_color_identities={"Card 0": {"R"}},
    )
    assert res_cmd.valid is False
    assert any("identidad de color" in err for err in res_cmd.errors)
    assert get_starting_life_for_format("commander") == 40


def test_catalog_cache_roundtrip(tmp_path: Path) -> None:
    cache_dir = tmp_path / "magic_cache"
    client = MagicCatalogClient(cache_dir=cache_dir)

    card_file = cache_dir / "cards" / "name_lightning_bolt.json"
    card_file.write_text('{"name": "Lightning Bolt", "mana_cost": "{R}"}', encoding="utf-8")

    set_file = cache_dir / "sets" / "cards_mh3.json"
    set_file.write_text('{"data": [{"name": "Ajani, Nacatl Avenger", "set": "mh3"}]}', encoding="utf-8")

    card = client.get_card_by_name("Lightning Bolt")
    set_cards = client.get_set_cards("mh3")

    assert card["name"] == "Lightning Bolt"
    assert len(set_cards) == 1
    assert set_cards[0]["set"] == "mh3"


def test_magic_strategist_priorities() -> None:
    plugin = MagicPlugin()
    state = plugin.create_initial_state(player_names=["Jace", "Chandra"])
    state.phase = "precombat_main"

    p1 = state.players["p1"]
    p1.zones["hand"].cards.extend(
        [
            Card(card_id="m1", name="Mountain", card_type="land"),
            Card(card_id="s1", name="Lightning Bolt", card_type="instant", metadata={"cmc": 1}),
        ]
    )

    strategist = HeuristicStrategist()

    move_land = strategist.suggest_move(state, "p1")
    assert move_land.action_type == "PLAY_LAND"
    assert move_land.card_id == "m1"

    p1.resources["land_played_turn"] = state.turn
    p1.zones["hand"].cards = [
        Card(card_id="s1", name="Lightning Bolt", card_type="instant", metadata={"cmc": 1})
    ]
    p1.zones["battlefield"].cards.append(
        Card(card_id="m1", name="Mountain", card_type="land", metadata={"tapped": False})
    )

    move_spell = strategist.suggest_move(state, "p1")
    assert move_spell.action_type == "CAST_SPELL"
    assert move_spell.card_id == "s1"


def test_magic_narrator_events() -> None:
    bus = EventBus()
    narrator = AnimeNarrator(bus)
    plugin = MagicPlugin()

    state = plugin.create_initial_state(event_bus=bus)
    plugin.add_mana("p1", {"R": 1}, event_bus=bus)
    plugin.push_to_stack(
        StackItem(item_id="1", controller_id="p1", source_card_id="s1", kind="spell", name="Lightning Bolt"),
        event_bus=bus,
    )
    plugin.resolve_top_stack_item(event_bus=bus)
    plugin.advance_phase(state, event_bus=bus)

    recorded_types = [line.event_type for line in narrator.history]
    assert "magic_game_initialized" in recorded_types
    assert "magic_mana_added" in recorded_types
    assert "magic_stack_pushed" in recorded_types
    assert "magic_stack_resolved" in recorded_types
    assert "magic_phase_advanced" in recorded_types


def test_priority_pass_resolves_stack() -> None:
    bus = EventBus()
    plugin = MagicPlugin()
    state = plugin.create_initial_state(event_bus=bus)

    plugin.push_to_stack(
        StackItem(item_id="s1", controller_id="p1", source_card_id="c1", kind="spell", name="Shock"),
        event_bus=bus,
    )
    assert len(plugin.stack) == 1

    assert plugin.pass_priority(state, "p1", event_bus=bus) is None
    assert len(plugin.stack) == 1

    resolved = plugin.pass_priority(state, "p2", event_bus=bus)
    assert resolved is not None
    assert resolved.name == "Shock"
    assert len(plugin.stack) == 0


def test_combat_attackers_blockers_and_trample_damage() -> None:
    plugin = MagicPlugin()
    state = plugin.create_initial_state(starting_life=20)
    state.turn = 2
    state.phase = "combat"

    p1 = state.players["p1"]
    p2 = state.players["p2"]

    attacker = Card(
        card_id="cr_atk",
        name="Colossal Dreadmaw",
        card_type="creature",
        atk=6,
        defense=6,
        metadata={"entered_turn": 1, "toughness": 6, "keywords": ["trample"]},
    )
    blocker = Card(
        card_id="cr_blk",
        name="Wall of Roots",
        card_type="creature",
        atk=0,
        defense=4,
        metadata={"entered_turn": 1, "toughness": 4},
    )
    p1.zones["battlefield"].cards.append(attacker)
    p2.zones["battlefield"].cards.append(blocker)

    attackers = plugin.declare_attackers(state, ["cr_atk"])
    assert attackers == ["cr_atk"]
    assert attacker.metadata["tapped"] is True

    blockers = plugin.declare_blockers(state, {"cr_atk": ["cr_blk"]})
    assert blockers == {"cr_atk": ["cr_blk"]}

    res = plugin.resolve_combat_damage(state, defender_id="p2")
    assert "cr_blk" in res.destroyed_card_ids
    assert res.damage_to_defenders.get("p2") == 2
    assert p2.resources["life"] == 18
    assert len(p2.zones["battlefield"].cards) == 0
    assert len(p2.zones["graveyard"].cards) == 1


def test_scryfall_to_card_and_set_sync(tmp_path: Path) -> None:
    cache_dir = tmp_path / "scryfall_sync"
    set_dir = cache_dir / "sets"
    set_dir.mkdir(parents=True, exist_ok=True)

    payload = {
        "data": [
            {
                "id": "scry_1",
                "name": "Glorybringer",
                "type_line": "Creature — Dragon",
                "mana_cost": "{3}{R}{R}",
                "cmc": 5,
                "power": "4",
                "toughness": "4",
                "color_identity": ["R"],
                "set": "akh",
                "keywords": ["Flying", "Haste"],
            }
        ]
    }
    (set_dir / "cards_akh.json").write_text(json.dumps(payload), encoding="utf-8")

    client = MagicCatalogClient(cache_dir=cache_dir)
    cards = client.sync_set_to_cards("akh")
    assert len(cards) == 1
    assert cards[0].name == "Glorybringer"
    assert cards[0].card_type == "creature"
    assert cards[0].atk == 4
    assert cards[0].metadata["toughness"] == 4
    assert "flying" in cards[0].metadata["keywords"]
    assert cards[0].metadata["haste"] is True

def test_magic_narrator_combat_and_priority_events() -> None:
    bus = EventBus()
    narrator = AnimeNarrator(bus)
    plugin = MagicPlugin()
    state = plugin.create_initial_state(starting_life=20, event_bus=bus)
    state.turn = 2
    state.phase = "combat"

    atk = Card(
        card_id="atk_1",
        name="Goblin Guide",
        card_type="creature",
        atk=2,
        defense=2,
        metadata={"entered_turn": 1, "toughness": 2, "keywords": ["haste"]},
    )
    state.players["p1"].zones["battlefield"].cards.append(atk)

    plugin.declare_attackers(state, ["atk_1"], event_bus=bus)
    plugin.declare_blockers(state, {"atk_1": []}, event_bus=bus)
    plugin.resolve_combat_damage(state, defender_id="p2", event_bus=bus)
    plugin.pass_priority(state, "p1", event_bus=bus)

    types = [line.event_type for line in narrator.history]
    assert "magic_attackers_declared" in types
    assert "magic_blockers_declared" in types
    assert "magic_combat_resolved" in types
    assert "magic_priority_passed" in types

def test_hub_magic_deck_validation_and_match_record(tmp_path: Path) -> None:
    from card_tcg_ia.plugins.user_hub import PlayerHubService

    hub = PlayerHubService(hub_dir=tmp_path / "hub")
    decklist = "\n".join(["4 Lightning Bolt", "4 Monastery Swiftspear"] + ["52 Mountain"])
    deck = hub.import_decklist_text(
        deck_name="Mono-Red Burn",
        raw_text=decklist,
        tcg_id="magic",
    )
    assert deck["tcg_id"] == "magic"
    assert deck["total_cards"] == 60

    validation = hub.validate_hub_magic_deck("Mono-Red Burn", format_name="standard")
    assert validation is not None
    assert validation.valid is True

    plugin = MagicPlugin()
    state = plugin.create_initial_state(player_names=["Tú", "Rival"], starting_life=20)
    state.players["p2"].resources["life"] = 0

    recorded = hub.record_magic_match_from_state(
        state=state,
        opponent="Rival",
        won=True,
        notes="Victoria en Turno 4",
    )
    assert recorded["tcg_id"] == "magic"
    assert recorded["result"] == "W"
    assert "Vidas finales" in recorded["notes"]

    stats = hub.get_player_stats(tcg_id="magic")
    assert stats["total_matches"] == 1
    assert stats["wins"] == 1

def test_hub_sync_magic_deck_from_cache(tmp_path: Path) -> None:
    from card_tcg_ia.plugins.user_hub import PlayerHubService

    cache_dir = tmp_path / "magic_cache"
    (cache_dir / "cards" / "name_lightning_bolt.json").parent.mkdir(parents=True, exist_ok=True)
    (cache_dir / "cards" / "name_lightning_bolt.json").write_text(
        '{"name": "Lightning Bolt", "mana_cost": "{R}", "cmc": 1}', encoding="utf-8"
    )
    (cache_dir / "cards" / "name_mountain.json").write_text(
        '{"name": "Mountain", "type_line": "Basic Land — Mountain", "cmc": 0}', encoding="utf-8"
    )

    hub = PlayerHubService(
        hub_dir=tmp_path / "hub",
        magic_catalog=MagicCatalogClient(cache_dir=cache_dir),
    )
    hub.import_decklist_text("Burn Test", "4 Lightning Bolt\n56 Mountain", tcg_id="magic")
    res = hub.sync_hub_magic_deck("Burn Test")
    assert res["synced"] is True
    assert res["unique_cards"] == 2
    assert res["cards_synced"] == 2

def test_tcg_selector_order_and_context_loading() -> None:
    from card_tcg_ia.core.tcg_selector import (
        format_tcg_menu_text,
        list_tcg_options,
        load_tcg_context,
        resolve_tcg_choice,
    )

    options = list_tcg_options()
    assert [o.index for o in options] == [1, 2, 3]
    assert "Yu-Gi-Oh!" in options[0].full_name
    assert "Pokémon" in options[1].full_name
    assert "Magic: The Gathering" in options[2].full_name

    assert resolve_tcg_choice("1") == options[0]
    assert resolve_tcg_choice("2") == options[1]
    assert resolve_tcg_choice("3") == options[2]
    assert resolve_tcg_choice("Magic: The Gathering") == options[2]

    menu_txt = format_tcg_menu_text()
    assert menu_txt.index("1) Yu-Gi-Oh!") < menu_txt.index("2) Pokémon") < menu_txt.index("3) Magic: The Gathering")

    magic_ctx = load_tcg_context("magic")
    assert magic_ctx["tcg_id"] == "magic"
    assert magic_ctx["starting_life"] == 20
    assert magic_ctx["plugin"].game_id == "magic"

from card_tcg_ia.core.models import Card

def test_magic_mana_payment_and_land_limit():
    plugin = MagicPlugin()
    state = plugin.create_initial_state(player_names=["Alice", "Bob"])
    state.phase = "precombat_main"

    plugin.add_mana("p1", {"R": 2, "G": 1})
    assert plugin.can_pay_mana("p1", {"R": 1, "generic": 2}) is True
    assert plugin.pay_mana("p1", {"R": 1, "generic": 2}) is True
    assert plugin.can_pay_mana("p1", {"U": 1}) is False

    land1 = Card(card_id="l1", name="Mountain", card_type="land", card_subtype="basic")
    land2 = Card(card_id="l2", name="Mountain", card_type="land", card_subtype="basic")
    state.players["p1"].zones["hand"].cards.extend([land1, land2])

    assert plugin.play_land(state, "p1", "l1") is True
    assert plugin.play_land(state, "p1", "l2") is False