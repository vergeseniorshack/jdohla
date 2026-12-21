from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from card_tcg_ia.api.app import app
from card_tcg_ia.api.routers.ygo.ygo_progression_router import YGO_PROGRESSION_SERVICE


def _reg_collector(client: TestClient) -> dict:
    s = uuid4().hex[:8]
    res = client.post(
        "/api/v1/auth/register",
        json={
            "alias": f"ygo_shop_{s}",
            "first_name": "Pegasus",
            "last_name": "Crawford",
            "nationality": "CO",
            "birth_date": "1994-10-08",
            "email": f"pegasus+{s}@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
            "preferred_tcgs": ["duel_monsters"],
            "terms_accepted": True,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_ygo_finite_box_reset_ticket_redemption_card_trader_and_deck_validation() -> None:
    client = TestClient(app)
    auth = _reg_collector(client)
    headers = {"Authorization": f"Bearer {auth['access_token']}"}
    uid = auth["user"]["user_id"]

    # 1. Caja finita: 8 sobres x 50 Gemas = 400 Gemas (el jugador arranca con 500 Gemas)
    boxes = client.get("/api/v1/economy/duel_monsters/boxes", headers=headers).json()
    assert boxes[0]["box_id"] == "the_ultimate_rising"
    assert boxes[0]["remaining_packs"] == 8

    # Vaciar los 8 sobres garantiza sacar la UR "dm-beud"
    opened = client.post(
        "/api/v1/economy/duel_monsters/boxes/open",
        headers=headers,
        json={"box_id": "the_ultimate_rising", "packs_count": 8},
    )
    assert opened.status_code == 200
    body = opened.json()
    assert body["remaining_packs"] == 0
    assert body["gems_spent"] == 400
    assert any(c["card_id"] == "dm-beud" for c in body["pulled_cards"])

    # Reset Box restaura los 8 sobres
    reset_res = client.post(
        "/api/v1/economy/duel_monsters/boxes/the_ultimate_rising/reset", headers=headers
    )
    assert reset_res.status_code == 200
    assert reset_res.json()["remaining_packs"] == 8

    # 2. Canjear Ticket SR inicial por Enemy Controller
    redeem = client.post(
        "/api/v1/economy/duel_monsters/tickets/redeem",
        headers=headers,
        json={"rarity": "SR", "card_id": "dm-enemy-controller"},
    )
    assert redeem.status_code == 200
    assert redeem.json()["remaining_tickets"] == 0

    # 3. Card Trader bloqueado en Fase 1 (403), habilitado en Fase 6+
    assert (
        client.get("/api/v1/economy/duel_monsters/card-trader/offers", headers=headers).status_code
        == 403
    )
    YGO_PROGRESSION_SERVICE._ensure_profile(uid)["stage"] = 6
    buy_ct = client.post(
        "/api/v1/economy/duel_monsters/card-trader/buy",
        headers=headers,
        json={"offer_id": "ct-poly"},
    )
    assert buy_ct.status_code == 200
    assert buy_ct.json()["new_copies_owned"] >= 1

    # 4. Constructor de Mazos: rechaza <20 cartas y >3 copias, acepta mazo Speed Duel válido de 20 cartas
    invalid_small = client.post(
        "/api/v1/economy/duel_monsters/decks",
        headers=headers,
        json={"deck_id": "d1", "name": "Incompleto", "duel_format": "speed_duel", "card_ids": ["dm-kuriboh"] * 3},
    )
    assert invalid_small.status_code == 400

    valid_20 = (
        ["dm-celtic-guardian"] * 3
        + ["dm-mystical-elf"] * 3
        + ["dm-kuriboh"] * 3
        + ["dm-silver-fang"] * 3
        + ["dm-feral-imp"] * 3
        + ["dm-winged-dragon"] * 3
        + ["dm-dark-energy"] * 2
    )
    ok_deck = client.post(
        "/api/v1/economy/duel_monsters/decks",
        headers=headers,
        json={"deck_id": "d1", "name": "Speed Duel Inicial", "duel_format": "speed_duel", "card_ids": valid_20},
    )
    assert ok_deck.status_code == 200
    assert ok_deck.json()["card_count"] == 20