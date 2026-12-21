# free signals: https://194-242-56-10.sslip.io/m/gh
﻿from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from card_tcg_ia.api.app import app
from card_tcg_ia.api.routers.pokemon.pokemon_progression_router import POKEMON_PROGRESSION_SERVICE


def _reg_collector(client: TestClient) -> dict:
    s = uuid4().hex[:8]
    res = client.post(
        "/api/v1/auth/register",
        json={
            "alias": f"oak_lab_{s}",
            "first_name": "Samuel",
            "last_name": "Oak",
            "nationality": "CO",
            "birth_date": "1990-02-27",
            "email": f"oak+{s}@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
            "preferred_tcgs": ["pokemon"],
            "terms_accepted": True,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_pokemon_boosters_dusting_crafting_wonder_pick_and_60_20_deck_rules() -> None:
    client = TestClient(app)
    auth = _reg_collector(client)
    headers = {"Authorization": f"Bearer {auth['access_token']}"}
    uid = auth["user"]["user_id"]

    # 1. Abrir 3 sobres con Cristales (15 cartas; varias ya están en 4 copias iniciales -> genera Trade Credits automáticos)
    packs = client.post(
        "/api/v1/economy/pokemon/packs/open",
        headers=headers,
        json={"expansion_id": "sv_stellar_crown", "packs_count": 3, "payment_method": "crystals"},
    )
    assert packs.status_code == 200
    assert len(packs.json()["pulled_cards"]) == 15
    assert packs.json()["amount_spent"] == 300

    # 2. En Nivel 1, Crafting (Nv. 3) y Wonder Pick (Nv. 6) están bloqueados con 403
    assert (
        client.post(
            "/api/v1/economy/pokemon/craft",
            headers=headers,
            json={"card_id": "pkm-mewtwo-ex", "copies": 1},
        ).status_code
        == 403
    )
    assert client.get("/api/v1/economy/pokemon/wonder-picks", headers=headers).status_code == 403

    # Subir a Nivel 6 para habilitar ambos
    POKEMON_PROGRESSION_SERVICE._ensure_profile(uid)["trainer_level"] = 6

    craft_res = client.post(
        "/api/v1/economy/pokemon/craft",
        headers=headers,
        json={"card_id": "pkm-mewtwo-ex", "copies": 1},
    )
    assert craft_res.status_code == 200
    assert craft_res.json()["new_copies_owned"] >= 1

    wp_res = client.post(
        "/api/v1/economy/pokemon/wonder-picks/pick",
        headers=headers,
        json={"board_id": "wp-charizard-showcase", "chosen_slot": 2},
    )
    assert wp_res.status_code == 200
    assert "picked_card" in wp_res.json()

    # 3. Constructor de Mazos: rechaza mazo sin Pokémon Básico (20 energías)
    no_basic = client.post(
        "/api/v1/economy/pokemon/decks",
        headers=headers,
        json={
            "deck_id": "bad-no-basic",
            "name": "Solo Energias",
            "match_format": "pocket",
            "card_ids": ["pkm-energy-fire"] * 20,
        },
    )
    assert no_basic.status_code == 400

    # Acepta mazo Pocket legal de 20 cartas (máx 2 copias por carta + energías básicas)
    valid_pocket_20 = (
        ["pkm-charmander"] * 2
        + ["pkm-charmeleon"] * 2
        + ["pkm-charizard-ex"] * 2
        + ["pkm-prof-research"] * 2
        + ["pkm-rare-candy"] * 2
        + ["pkm-poke-ball"] * 2
        + ["pkm-energy-fire"] * 8
    )
    ok_pocket = client.post(
        "/api/v1/economy/pokemon/decks",
        headers=headers,
        json={
            "deck_id": "pkm-pocket-fire",
            "name": "Charizard Pocket",
            "match_format": "pocket",
            "card_ids": valid_pocket_20,
        },
    )
    assert ok_pocket.status_code == 200
    assert ok_pocket.json()["card_count"] == 20

    # Acepta mazo Standard legal de 60 cartas exactas (hasta 4 copias + Energías Básicas ilimitadas)
    valid_standard_60 = (
        ["pkm-charmander"] * 4
        + ["pkm-pikachu"] * 4
        + ["pkm-eevee"] * 4
        + ["pkm-prof-research"] * 4
        + ["pkm-ultra-ball"] * 4
        + ["pkm-rare-candy"] * 4
        + ["pkm-poke-ball"] * 4
        + ["pkm-energy-fire"] * 16
        + ["pkm-energy-lightning"] * 16
    )
    ok_standard = client.post(
        "/api/v1/economy/pokemon/decks",
        headers=headers,
        json={
            "deck_id": "pkm-std-60",
            "name": "Standard Fire Lightning",
            "match_format": "standard",
            "card_ids": valid_standard_60,
        },
    )
    assert ok_standard.status_code == 200
    assert ok_standard.json()["card_count"] == 60