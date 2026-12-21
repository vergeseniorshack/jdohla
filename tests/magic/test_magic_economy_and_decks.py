# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
﻿from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from card_tcg_ia.api.app import app
from card_tcg_ia.api.routers.magic.magic_progression_router import MAGIC_PROGRESSION_SERVICE


def _reg_archmage(client: TestClient) -> dict:
    s = uuid4().hex[:8]
    res = client.post(
        "/api/v1/auth/register",
        json={
            "alias": f"urza_artificer_{s}",
            "first_name": "Urza",
            "last_name": "Planeswalker",
            "nationality": "CO",
            "birth_date": "1991-09-10",
            "email": f"urza+{s}@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
            "preferred_tcgs": ["magic"],
            "terms_accepted": True,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_magic_wildcard_wheel_vault_crafting_standard_and_commander_100_singleton() -> None:
    client = TestClient(app)
    auth = _reg_archmage(client)
    headers = {"Authorization": f"Bearer {auth['access_token']}"}
    uid = auth["user"]["user_id"]

    # Dar oro suficiente para abrir 6 sobres y disparar un ciclo completo de la Wildcard Wheel
    raw = MAGIC_PROGRESSION_SERVICE._ensure_profile(uid)
    raw["wallet"]["gold"] = 8000

    opened = client.post(
        "/api/v1/economy/magic/packs/open",
        headers=headers,
        json={"set_id": "fdn_foundations", "packs_count": 6, "payment_method": "gold"},
    )
    assert opened.status_code == 200
    b_open = opened.json()
    assert len(b_open["pulled_cards"]) == 48
    assert b_open["wheel_wildcards_earned"]["U"] == 1
    assert b_open["wheel_wildcards_earned"]["R"] == 1

    # Crafting bloqueado en Nivel 1 (403); subir a Nivel 6 habilita Wildcard Crafting y Brawl / Commander
    assert (
        client.post(
            "/api/v1/economy/magic/wildcards/craft",
            headers=headers,
            json={"card_id": "mtg-nicol-bolas-dragon-god", "copies": 1},
        ).status_code
        == 403
    )
    raw["spark_level"] = 6

    craft_bolas = client.post(
        "/api/v1/economy/magic/wildcards/craft",
        headers=headers,
        json={"card_id": "mtg-nicol-bolas-dragon-god", "copies": 1},
    )
    assert craft_bolas.status_code == 200
    assert craft_bolas.json()["wildcard_rarity_used"] == "M"

    # Probar apertura de The Vault al llegar a >= 100%
    raw["wallet"]["vault_progress_pct"] = 102.5
    vault_res = client.post("/api/v1/economy/magic/vault/open", headers=headers)
    assert vault_res.status_code == 200
    assert vault_res.json()["granted_wildcards"] == {"M": 1, "R": 2, "U": 3}

    # Constructor Standard Bo3: 60 cartas válidas + banquillo de 2 cartas
    std_main_60 = (
        ["mtg-counterspell"] * 4
        + ["mtg-lightning-strike"] * 4
        + ["mtg-opt"] * 4
        + ["mtg-shock"] * 4
        + ["mtg-island"] * 22
        + ["mtg-mountain"] * 22
    )
    ok_std = client.post(
        "/api/v1/economy/magic/decks",
        headers=headers,
        json={
            "deck_id": "mtg-izzet-std",
            "name": "Izzet Tempo Bo3",
            "match_format": "standard_bo3",
            "main_deck_ids": std_main_60,
            "sideboard_ids": ["mtg-duress"] * 2,
        },
    )
    assert ok_std.status_code == 200
    assert ok_std.json()["total_main_count"] == 60
    assert ok_std.json()["sideboard_count"] == 2

    # Constructor Brawl / Commander: rechaza carta fuera de la Identidad de Color de Niv-Mizzet (U/R no permite Swamp 'B')
    bad_color_99 = ["mtg-swamp"] + ["mtg-island"] * 49 + ["mtg-mountain"] * 49
    bad_cmd = client.post(
        "/api/v1/economy/magic/decks",
        headers=headers,
        json={
            "deck_id": "bad-cmd",
            "name": "Illegal Color Identity",
            "match_format": "brawl_commander",
            "commander_id": "mtg-niv-mizzet-parun",
            "main_deck_ids": bad_color_99,
        },
    )
    assert bad_cmd.status_code == 400

    # Acepta mazo Brawl / Commander 100 cartas Singleton con Comandante Nicol Bolas (U/B/R)
    valid_grixis_99 = (
        [
            "mtg-niv-mizzet-parun",
            "mtg-shivan-dragon",
            "mtg-counterspell",
            "mtg-lightning-strike",
            "mtg-go-for-the-throat",
            "mtg-arcane-signet",
            "mtg-opt",
            "mtg-shock",
            "mtg-duress",
            "mtg-command-tower",
        ]
        + ["mtg-island"] * 30
        + ["mtg-swamp"] * 30
        + ["mtg-mountain"] * 29
    )
    ok_cmd = client.post(
        "/api/v1/economy/magic/decks",
        headers=headers,
        json={
            "deck_id": "mtg-bolas-brawl",
            "name": "Nicol Bolas Grixis Singleton",
            "match_format": "brawl_commander",
            "commander_id": "mtg-nicol-bolas-dragon-god",
            "main_deck_ids": valid_grixis_99,
        },
    )
    assert ok_cmd.status_code == 200
    assert ok_cmd.json()["total_main_count"] == 100
    assert ok_cmd.json()["color_identity"] == ["B", "R", "U"]