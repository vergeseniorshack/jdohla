# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from card_tcg_ia.api.app import app

client = TestClient(app)


@pytest.mark.parametrize("tcg_id", ["duel_monsters", "pokemon", "magic"])
def test_custom_ruleset_singleton_pauper_and_banlist(tcg_id: str) -> None:
    create_resp = client.post(
        "/api/v1/draft/rulesets",
        json={
            "tcg_id": tcg_id,
            "name": f"{tcg_id.upper()} Singleton Pauper",
            "min_deck_size": 4,
            "max_deck_size": 10,
            "singleton": True,
            "allowed_rarities": ["common"],
            "banned_cards": ["broken-boss-001"],
        },
    )
    assert create_resp.status_code == 200
    ruleset_id = create_resp.json()["ruleset_id"]

    # Caso ilegal: duplicado en singleton + carta baneada + rareza ultra_rare
    bad_resp = client.post(
        f"/api/v1/draft/rulesets/{ruleset_id}/validate-deck",
        json={
            "deck_cards": ["c1", "c1", "broken-boss-001", "rare-card"],
            "card_rarities": {"c1": "common", "broken-boss-001": "common", "rare-card": "ultra_rare"},
        },
    )
    assert bad_resp.status_code == 200
    bad_data = bad_resp.json()
    assert bad_data["is_legal"] is False
    assert len(bad_data["violations"]) >= 3

    # Caso legal: 4 cartas únicas comunes
    ok_resp = client.post(
        f"/api/v1/draft/rulesets/{ruleset_id}/validate-deck",
        json={
            "deck_cards": ["c1", "c2", "c3", "c4"],
            "card_rarities": {"c1": "common", "c2": "common", "c3": "common", "c4": "common"},
        },
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["is_legal"] is True


@pytest.mark.parametrize("tcg_id", ["duel_monsters", "pokemon", "magic"])
def test_cube_draft_pick_and_pass_to_temporary_deck(tcg_id: str) -> None:
    # Ruleset corto de 4 cartas para probar el ciclo completo rápido
    rs_resp = client.post(
        "/api/v1/draft/rulesets",
        json={
            "tcg_id": tcg_id,
            "name": f"Mini Cube {tcg_id}",
            "min_deck_size": 4,
            "max_deck_size": 10,
            "max_copies_per_card": 4,
        },
    )
    ruleset_id = rs_resp.json()["ruleset_id"]

    # Sala de 2 asientos (host + 1 bot), 2 sobres por jugador, 2 cartas por sobre
    room_resp = client.post(
        "/api/v1/draft/rooms",
        json={
            "tcg_id": tcg_id,
            "host_user_id": "player_host",
            "mode": "cube_draft",
            "ruleset_id": ruleset_id,
            "max_seats": 2,
            "packs_per_player": 2,
            "pack_size": 2,
            "auto_fill_bots": True,
        },
    )
    assert room_resp.status_code == 200
    room_id = room_resp.json()["room_id"]

    start_resp = client.post(f"/api/v1/draft/rooms/{room_id}/start", json={"rng_seed": 42})
    assert start_resp.status_code == 200
    assert start_resp.json()["status"] == "drafting"

    # Hacer los 4 picks (2 sobres x 2 cartas), verificando rotación de sobres
    for _ in range(4):
        state = client.get(
            f"/api/v1/draft/rooms/{room_id}", params={"viewer_user_id": "player_host"}
        ).json()
        host_seat = state["seats"][0]
        card_to_pick = host_seat["active_pack"][0]["card_id"]
        pick_resp = client.post(
            f"/api/v1/draft/rooms/{room_id}/pick",
            json={"user_id": "player_host", "card_id": card_to_pick},
        )
        assert pick_resp.status_code == 200

    after_draft = client.get(
        f"/api/v1/draft/rooms/{room_id}", params={"viewer_user_id": "player_host"}
    ).json()
    assert after_draft["status"] == "deckbuilding"
    drafted_cards = [c["card_id"] for c in after_draft["seats"][0]["drafted_pool"]]
    assert len(drafted_cards) == 4

    # Intentar colar una carta fuera del pool debe fallar con 422
    cheat_resp = client.post(
        f"/api/v1/draft/rooms/{room_id}/submit-deck",
        json={"user_id": "player_host", "deck_cards": drafted_cards[:3] + ["injected-illegal-card"]},
    )
    assert cheat_resp.status_code == 422

    # Enviar el mazo legítimo con el pool drafteado completa la sala
    submit_resp = client.post(
        f"/api/v1/draft/rooms/{room_id}/submit-deck",
        json={"user_id": "player_host", "deck_cards": drafted_cards},
    )
    assert submit_resp.status_code == 200
    assert submit_resp.json()["is_legal"] is True
    assert submit_resp.json()["room_status"] == "completed"


def test_magic_and_pokemon_sealed_allows_unlimited_basics() -> None:
    rs_id = client.post(
        "/api/v1/draft/rulesets",
        json={
            "tcg_id": "magic",
            "name": "Magic Mini Sealed",
            "min_deck_size": 6,
            "max_deck_size": 12,
        },
    ).json()["ruleset_id"]

    room_id = client.post(
        "/api/v1/draft/rooms",
        json={
            "tcg_id": "magic",
            "host_user_id": "planeswalker_1",
            "mode": "sealed",
            "ruleset_id": rs_id,
            "max_seats": 2,
            "packs_per_player": 1,
            "pack_size": 4,
            "auto_fill_bots": True,
        },
    ).json()["room_id"]

    started = client.post(f"/api/v1/draft/rooms/{room_id}/start", json={"rng_seed": 7}).json()
    assert started["status"] == "deckbuilding"

    pool = [c["card_id"] for c in started["seats"][0]["drafted_pool"]]
    # 4 cartas del pool + 3 tierras básicas añadidas fuera del sobre
    submit = client.post(
        f"/api/v1/draft/rooms/{room_id}/submit-deck",
        json={"user_id": "planeswalker_1", "deck_cards": pool + ["island", "island", "mountain"]},
    )
    assert submit.status_code == 200
    assert submit.json()["is_legal"] is True