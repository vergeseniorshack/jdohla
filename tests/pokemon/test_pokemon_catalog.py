# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
﻿import json
from pathlib import Path
from typing import Any

from card_tcg_ia.plugins.pokemon import (
    PokemonCatalogClient,
    PokemonTCGPlugin,
    is_card_legal_in_format,
    validate_pokemon_deck,
)


def test_pokemon_catalog_normalize_cards_and_sets_offline(tmp_path: Path, monkeypatch: Any) -> None:
    client = PokemonCatalogClient(cache_dir=tmp_path / "pkmn_cache")

    sample_sets_payload = {
        "data": [
            {
                "id": "sv5",
                "name": "Temporal Forces",
                "series": "Scarlet & Violet",
                "printedTotal": 162,
                "total": 218,
                "releaseDate": "2024/03/22",
                "updatedAt": "2026/04/10 00:00:00",
                "ptcgoCode": "TEF",
                "legalities": {"unlimited": "Legal", "standard": "Legal", "expanded": "Legal"},
                "images": {"symbol": "https://images.pokemontcg.io/sv5/symbol.png"},
            }
        ],
        "totalCount": 165,
    }

    sample_cards_payload = {
        "data": [
            {
                "id": "sv5-100",
                "name": "Iron Crown ex",
                "supertype": "Pokémon",
                "subtypes": ["Basic", "Future", "ex"],
                "hp": "220",
                "types": ["Psychic"],
                "regulationMark": "H",
                "abilities": [
                    {"name": "Cobalt Command", "type": "Ability", "text": "Future attacks do +20 damage."}
                ],
                "attacks": [
                    {
                        "name": "Twin Shotels",
                        "cost": ["Psychic", "Colorless", "Colorless"],
                        "damage": "50+",
                        "text": "Hits 2 targets.",
                    }
                ],
                "weaknesses": [{"type": "Darkness", "value": "×2"}],
                "resistances": [{"type": "Fighting", "value": "-30"}],
                "convertedRetreatCost": 2,
                "set": {"id": "sv5", "name": "Temporal Forces", "series": "Scarlet & Violet"},
                "number": "100",
                "rarity": "Double Rare",
                "legalities": {"standard": "Legal", "expanded": "Legal", "unlimited": "Legal"},
                "images": {"small": "https://images.pokemontcg.io/sv5/100.png"},
            },
            {
                "id": "sv5-157",
                "name": "Prime Catcher",
                "supertype": "Trainer",
                "subtypes": ["Item", "ACE SPEC"],
                "regulationMark": "H",
                "set": {"id": "sv5", "name": "Temporal Forces", "series": "Scarlet & Violet"},
                "legalities": {"standard": "Legal", "expanded": "Legal", "unlimited": "Legal"},
            },
            {
                "id": "sv1-258",
                "name": "Basic Fire Energy",
                "supertype": "Energy",
                "subtypes": ["Basic"],
                "legalities": {"standard": "Legal", "expanded": "Legal", "unlimited": "Legal"},
            },
        ]
    }

    def fake_fetch(
        endpoint: str,
        params: dict[str, Any] | None = None,
        force_refresh: bool = False,
        bypass_cache: bool = False,
    ) -> Any:
        if endpoint == "sets":
            return sample_sets_payload
        return sample_cards_payload

    monkeypatch.setattr(client, "_fetch_json", fake_fetch)

    version = client.check_db_version()
    assert version["database_version"] == "165:sv5"
    assert (tmp_path / "pkmn_cache" / "db_version.json").exists()

    # Si cambia totalCount detecta actualización en sync_if_updated
    sample_sets_payload["totalCount"] = 166
    sync_report = client.sync_if_updated()
    assert sync_report["updated"] is True
    assert sync_report["previous_version"] == "165:sv5"
    assert sync_report["current_version"] == "166:sv5"

    sets = client.list_sets(standard_only=True)
    assert len(sets) == 1
    assert sets[0]["set_id"] == "sv5"

    cards = client.search_cards(name="Iron Crown", regulation_mark="H", format_legality="standard")
    assert len(cards) == 3

    iron_crown, prime_catcher, fire_energy = cards
    assert iron_crown.card_type == "pokemon"
    assert iron_crown.metadata["hp"] == 220
    assert iron_crown.metadata["prize_value"] == 2
    assert iron_crown.metadata["rule_box"] == "ex"
    assert iron_crown.metadata["attacks"][0]["damage"] == 50

    assert prime_catcher.card_type == "trainer"
    assert prime_catcher.card_subtype == "item"
    assert prime_catcher.metadata["rule_box"] == "ace_spec"

    assert fire_energy.card_type == "energy"
    assert fire_energy.card_subtype == "basic"
    assert fire_energy.metadata["energy_type"] == "fire"


def test_pokemon_format_rotation_2026_and_deck_validator() -> None:
    plugin = PokemonTCGPlugin()

    # Carta con marca H es legal en Standard 2026-27; marca G rotó fuera de Standard pero sigue en Expanded
    legal_mon = plugin.make_pokemon_card("pk-h", "Pikachu ex", hp=200, pokemon_type="lightning", prize_value=2, rule_box="ex")
    legal_mon.metadata["regulation_mark"] = "H"

    rotated_mon = plugin.make_pokemon_card("pk-g", "Charizard ex", hp=330, pokemon_type="fire", prize_value=2, rule_box="ex")
    rotated_mon.metadata["regulation_mark"] = "G"
    rotated_mon.metadata["legalities"] = {"expanded": "legal", "unlimited": "legal"}

    assert is_card_legal_in_format(legal_mon, "standard") is True
    assert is_card_legal_in_format(rotated_mon, "standard") is False
    assert is_card_legal_in_format(rotated_mon, "expanded") is True

    # Construir un mazo Standard legal de 60 cartas (4 Pikachu ex + 4 Poción + 1 ACE SPEC + 51 Energías Básicas)
    valid_deck = [
        plugin.make_pokemon_card(f"pika-{i}", "Pikachu ex", hp=200, pokemon_type="lightning", prize_value=2, rule_box="ex")
        for i in range(4)
    ]
    for c in valid_deck:
        c.metadata["regulation_mark"] = "H"

    for i in range(4):
        pot = plugin.make_trainer_card(f"pot-{i}", "Poción", trainer_subtype="item", effect="heal", amount=30)
        pot.metadata["regulation_mark"] = "H"
        valid_deck.append(pot)

    ace = plugin.make_trainer_card("ace-1", "Prime Catcher", trainer_subtype="item", rule_box="ace_spec")
    ace.metadata["regulation_mark"] = "H"
    valid_deck.append(ace)

    # 51 energías básicas (permiten más de 4 copias sin límite)
    for i in range(51):
        valid_deck.append(plugin.make_basic_energy(f"en-{i}", "lightning", name="Basic Lightning Energy"))

    res_ok = validate_pokemon_deck(valid_deck, format_name="standard", expected_size=60)
    assert res_ok.valid is True
    assert res_ok.errors == []

    # Provocar errores: 5ta copia de Poción, 2da ACE SPEC y carta con marca G rotada
    invalid_deck = list(valid_deck[:-3])
    extra_pot = plugin.make_trainer_card("pot-5", "Poción", trainer_subtype="item")
    extra_pot.metadata["regulation_mark"] = "H"
    extra_ace = plugin.make_trainer_card("ace-2", "Hero's Cape", trainer_subtype="tool", rule_box="ace_spec")
    extra_ace.metadata["regulation_mark"] = "H"
    invalid_deck.extend([extra_pot, extra_ace, rotated_mon])

    res_bad = validate_pokemon_deck(invalid_deck, format_name="standard", expected_size=60)
    assert res_bad.valid is False
    assert any("Exceso de copias para 'Poción'" in err for err in res_bad.errors)
    assert any("ACE SPEC" in err for err in res_bad.errors)
    assert any("no legal en formato 'standard'" in err for err in res_bad.errors)
