# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import math

import pytest
from fastapi.testclient import TestClient

from card_tcg_ia.api.app import app

client = TestClient(app)


def test_hypergeometric_exact_probabilities_endpoint() -> None:
    resp = client.post(
        "/api/v1/deck-lab/hypergeometric",
        json={
            "queries": [
                {
                    "label": "ygo_12_starters_in_40",
                    "population_size": 40,
                    "success_states": 12,
                    "sample_size": 5,
                    "min_successes": 1,
                },
                {
                    "label": "zero_garnets_2_in_40",
                    "population_size": 40,
                    "success_states": 2,
                    "sample_size": 5,
                    "min_successes": 0,
                    "max_successes": 0,
                },
            ]
        },
    )
    assert resp.status_code == 200
    results = {r["label"]: r["probability"] for r in resp.json()["results"]}

    expected_starter = 1.0 - (math.comb(28, 5) / math.comb(40, 5))
    expected_no_garnet = math.comb(38, 5) / math.comb(40, 5)

    assert results["ygo_12_starters_in_40"] == pytest.approx(expected_starter, rel=1e-5)
    assert results["zero_garnets_2_in_40"] == pytest.approx(expected_no_garnet, rel=1e-5)


@pytest.mark.parametrize("tcg_id", ["duel_monsters", "pokemon", "magic"])
def test_deck_lab_analyze_monte_carlo_and_brick_detection(tcg_id: str) -> None:
    if tcg_id == "duel_monsters":
        healthy_cards = [
            {"card_id": "starter-a", "quantity": 14, "role": "starter", "cost": 4},
            {"card_id": "extender-b", "quantity": 12, "role": "extender", "cost": 4},
            {"card_id": "handtrap-c", "quantity": 12, "role": "handtrap", "cost": 3},
            {"card_id": "engine-d", "quantity": 2, "role": "other", "cost": 1},
        ]
        bricky_cards = [
            {"card_id": "lonely-starter", "quantity": 2, "role": "starter", "cost": 4},
            {"card_id": "dead-garnet", "quantity": 10, "role": "garnet", "cost": 8},
            {"card_id": "reactive-trap", "quantity": 28, "role": "board_breaker", "cost": 0},
        ]
    elif tcg_id == "pokemon":
        healthy_cards = [
            {"card_id": "basic-mon", "quantity": 14, "role": "basic_pokemon", "cost": 1},
            {"card_id": "prof-research", "quantity": 14, "role": "supporter", "cost": 0},
            {"card_id": "ultra-ball", "quantity": 16, "role": "item", "cost": 0},
            {"card_id": "fire-energy", "quantity": 12, "role": "energy", "cost": 0},
            {"card_id": "ace-spec-one", "quantity": 4, "role": "evolution", "cost": 2, "is_key_card": True},
        ]
        bricky_cards = [
            {"card_id": "rare-basic", "quantity": 2, "role": "basic_pokemon", "cost": 1},
            {"card_id": "stage2-clunk", "quantity": 48, "role": "evolution", "cost": 3, "is_key_card": True},
            {"card_id": "blank-filler", "quantity": 10, "role": "other", "cost": 2},
        ]
    else:
        healthy_cards = [
            {"card_id": "basic-land", "quantity": 24, "role": "land", "cost": 0},
            {"card_id": "two-drop", "quantity": 20, "role": "creature", "cost": 2},
            {"card_id": "three-drop", "quantity": 16, "role": "spell", "cost": 3},
        ]
        bricky_cards = [
            {"card_id": "scarce-land", "quantity": 6, "role": "land", "cost": 0},
            {"card_id": "seven-drop-titan", "quantity": 54, "role": "creature", "cost": 7},
        ]

    healthy_resp = client.post(
        "/api/v1/deck-lab/analyze",
        json={"tcg_id": tcg_id, "cards": healthy_cards, "iterations": 1000, "rng_seed": 99},
    )
    assert healthy_resp.status_code == 200
    healthy_data = healthy_resp.json()

    brick_resp = client.post(
        "/api/v1/deck-lab/analyze",
        json={"tcg_id": tcg_id, "cards": bricky_cards, "iterations": 1000, "rng_seed": 99},
    )
    assert brick_resp.status_code == 200
    brick_data = brick_resp.json()

    assert (
        healthy_data["monte_carlo"]["playable_hand_rate"]
        > brick_data["monte_carlo"]["playable_hand_rate"]
    )
    assert brick_data["monte_carlo"]["brick_rate"] > 0.50
    assert len(brick_data["ratio_recommendations"]) >= 1


def test_pokemon_goldfish_forced_mulligan_prizes_and_turn1_supporter_rule() -> None:
    resp = client.post(
        "/api/v1/deck-lab/goldfish",
        json={
            "tcg_id": "pokemon",
            "turns": 3,
            "going_first": True,
            "rng_seed": 11,
            "cards": [
                {"card_id": "charmander", "quantity": 12, "role": "basic_pokemon"},
                {"card_id": "iono", "quantity": 20, "role": "supporter"},
                {"card_id": "nest-ball", "quantity": 12, "role": "item"},
                {"card_id": "fire-energy", "quantity": 12, "role": "energy"},
                {"card_id": "charizard-ex", "quantity": 4, "role": "evolution", "is_key_card": True},
            ],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["prizes_set_aside"] == 6
    assert len(data["turn_logs"]) == 3
    # Quien va primero en Pokémon TCG no puede activar Supporter en el Turno 1
    assert data["turn_logs"][0]["supporters_played"] == 0


def test_magic_goldfish_mana_curve_and_land_drops() -> None:
    resp = client.post(
        "/api/v1/deck-lab/goldfish",
        json={
            "tcg_id": "magic",
            "turns": 3,
            "going_first": True,
            "rng_seed": 7,
            "cards": [
                {"card_id": "mountain", "quantity": 24, "role": "land", "cost": 0},
                {"card_id": "swiftspear", "quantity": 18, "role": "creature", "cost": 1},
                {"card_id": "lightning-strike", "quantity": 18, "role": "spell", "cost": 2},
            ],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["turn_logs"]) == 3
    assert data["summary"]["final_lands_or_mana"] >= 2
    assert data["summary"]["total_cards_played"] >= 3


def test_ygo_goldfish_going_first_draw_rule_and_copilot_advice() -> None:
    deck = [
        {"card_id": "aluber", "quantity": 15, "role": "starter", "cost": 4},
        {"card_id": "branded-fusion", "quantity": 15, "role": "extender", "cost": 4},
        {"card_id": "ash-blossom", "quantity": 10, "role": "handtrap", "cost": 3},
    ]

    first_resp = client.post(
        "/api/v1/deck-lab/goldfish",
        json={
            "tcg_id": "duel_monsters",
            "turns": 3,
            "going_first": True,
            "rng_seed": 21,
            "include_copilot_advice": True,
            "cards": deck,
        },
    )
    assert first_resp.status_code == 200
    first_data = first_resp.json()
    assert first_data["turn_logs"][0]["cards_drawn"] == []
    assert len(first_data["turn_logs"][1]["cards_drawn"]) == 1
    assert first_data["copilot_advice"] is not None

    second_resp = client.post(
        "/api/v1/deck-lab/goldfish",
        json={
            "tcg_id": "duel_monsters",
            "turns": 3,
            "going_first": False,
            "rng_seed": 21,
            "cards": deck,
        },
    )
    assert second_resp.status_code == 200
    assert len(second_resp.json()["turn_logs"][0]["cards_drawn"]) == 1