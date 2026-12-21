# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from card_tcg_ia.api.app import app

client = TestClient(app)


@pytest.mark.parametrize("tcg_id", ["duel_monsters", "pokemon", "magic"])
def test_p2p_atomic_escrow_swap_and_double_spend_block(tcg_id: str) -> None:
    suffix = uuid.uuid4().hex[:6]
    alice = f"alice_{tcg_id}_{suffix}"
    bob = f"bob_{tcg_id}_{suffix}"

    # 1) Sembrar colecciones de Alice y Bob
    r1 = client.post(
        "/api/v1/social/exchange/inventory",
        json={
            "user_id": alice,
            "tcg_id": tcg_id,
            "cards": [{"card_id": "boss-dragon-01", "quantity": 1, "rarity": "ultra_rare"}],
        },
    )
    assert r1.status_code == 200

    r2 = client.post(
        "/api/v1/social/exchange/inventory",
        json={
            "user_id": bob,
            "tcg_id": tcg_id,
            "cards": [{"card_id": "staple-spell-01", "quantity": 2, "rarity": "super_rare"}],
        },
    )
    assert r2.status_code == 200

    # 2) Alice ofrece su única copia Ultra Rare (16 pts) por 2 Super Rare de Bob (16 pts)
    offer_resp = client.post(
        "/api/v1/social/exchange/trades",
        json={
            "tcg_id": tcg_id,
            "proposer_user_id": alice,
            "recipient_user_id": bob,
            "offered_cards": [{"card_id": "boss-dragon-01", "quantity": 1, "rarity": "ultra_rare"}],
            "requested_cards": [{"card_id": "staple-spell-01", "quantity": 2, "rarity": "super_rare"}],
            "enforce_rarity_parity": True,
        },
    )
    assert offer_resp.status_code == 200
    offer_id = offer_resp.json()["offer_id"]

    # 3) Intento de doble gasto mientras la carta está en Escrow debe fallar con 400
    double_spend = client.post(
        "/api/v1/social/exchange/trades",
        json={
            "tcg_id": tcg_id,
            "proposer_user_id": alice,
            "recipient_user_id": bob,
            "offered_cards": [{"card_id": "boss-dragon-01", "quantity": 1, "rarity": "ultra_rare"}],
            "requested_cards": [{"card_id": "staple-spell-01", "quantity": 1, "rarity": "super_rare"}],
            "enforce_rarity_parity": False,
        },
    )
    assert double_spend.status_code == 400

    # 4) Bob acepta y el intercambio se ejecuta de forma atómica
    accept_resp = client.post(
        f"/api/v1/social/exchange/trades/{offer_id}/accept",
        json={"acting_user_id": bob},
    )
    assert accept_resp.status_code == 200
    assert accept_resp.json()["status"] == "accepted"

    alice_inv = {
        c["card_id"]: c
        for c in client.get(
            f"/api/v1/social/exchange/inventory/{alice}", params={"tcg_id": tcg_id}
        ).json()["inventory"]
    }
    bob_inv = {
        c["card_id"]: c
        for c in client.get(
            f"/api/v1/social/exchange/inventory/{bob}", params={"tcg_id": tcg_id}
        ).json()["inventory"]
    }

    assert "boss-dragon-01" not in alice_inv
    assert alice_inv["staple-spell-01"]["owned_qty"] == 2
    assert bob_inv["boss-dragon-01"]["owned_qty"] == 1


@pytest.mark.parametrize("tcg_id", ["duel_monsters", "pokemon", "magic"])
def test_p2p_rarity_parity_guard_and_cancel_unlock(tcg_id: str) -> None:
    suffix = uuid.uuid4().hex[:6]
    u1 = f"trader1_{tcg_id}_{suffix}"
    u2 = f"trader2_{tcg_id}_{suffix}"

    client.post(
        "/api/v1/social/exchange/inventory",
        json={
            "user_id": u1,
            "tcg_id": tcg_id,
            "cards": [
                {"card_id": "filler-common", "quantity": 1, "rarity": "common"},
                {"card_id": "mid-rare", "quantity": 1, "rarity": "rare"},
            ],
        },
    )
    client.post(
        "/api/v1/social/exchange/inventory",
        json={
            "user_id": u2,
            "tcg_id": tcg_id,
            "cards": [
                {"card_id": "chase-mythic", "quantity": 1, "rarity": "mythic"},
                {"card_id": "peer-rare", "quantity": 1, "rarity": "rare"},
            ],
        },
    )

    # 1 Common (1 pt) por 1 Mythic (16 pts) debe rechazarse con paridad activa
    unfair = client.post(
        "/api/v1/social/exchange/trades",
        json={
            "tcg_id": tcg_id,
            "proposer_user_id": u1,
            "recipient_user_id": u2,
            "offered_cards": [{"card_id": "filler-common", "quantity": 1, "rarity": "common"}],
            "requested_cards": [{"card_id": "chase-mythic", "quantity": 1, "rarity": "mythic"}],
            "enforce_rarity_parity": True,
        },
    )
    assert unfair.status_code == 400

    # Oferta justa Rare por Rare -> cancelar -> verificar liberación del bloqueo
    fair = client.post(
        "/api/v1/social/exchange/trades",
        json={
            "tcg_id": tcg_id,
            "proposer_user_id": u1,
            "recipient_user_id": u2,
            "offered_cards": [{"card_id": "mid-rare", "quantity": 1, "rarity": "rare"}],
            "requested_cards": [{"card_id": "peer-rare", "quantity": 1, "rarity": "rare"}],
        },
    )
    assert fair.status_code == 200
    offer_id = fair.json()["offer_id"]

    cancel_resp = client.post(
        f"/api/v1/social/exchange/trades/{offer_id}/cancel",
        json={"acting_user_id": u1},
    )
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "cancelled"

    inv_after = {
        c["card_id"]: c
        for c in client.get(
            f"/api/v1/social/exchange/inventory/{u1}", params={"tcg_id": tcg_id}
        ).json()["inventory"]
    }
    assert inv_after["mid-rare"]["locked_qty"] == 0
    assert inv_after["mid-rare"]["available_qty"] == 1


@pytest.mark.parametrize("tcg_id", ["duel_monsters", "pokemon", "magic"])
def test_deck_lending_friendly_only_and_auto_expiration_unlock(tcg_id: str) -> None:
    suffix = uuid.uuid4().hex[:6]
    owner = f"lender_{tcg_id}_{suffix}"
    friend = f"borrower_{tcg_id}_{suffix}"

    client.post(
        "/api/v1/social/exchange/inventory",
        json={
            "user_id": owner,
            "tcg_id": tcg_id,
            "cards": [
                {"card_id": "starter-core", "quantity": 3, "rarity": "rare"},
                {"card_id": "finisher-ace", "quantity": 1, "rarity": "ultra_rare"},
            ],
        },
    )

    # Prohibido crear préstamos habilitados para ranked
    bad_ctx = client.post(
        "/api/v1/social/exchange/loans",
        json={
            "tcg_id": tcg_id,
            "owner_user_id": owner,
            "borrower_user_id": friend,
            "deck_name": "Illegal Ranked Loan",
            "deck_cards": ["starter-core", "finisher-ace"],
            "allowed_contexts": ["ranked"],
        },
    )
    assert bad_ctx.status_code == 400

    # Crear préstamo legítimo por 24 horas
    loan_resp = client.post(
        "/api/v1/social/exchange/loans",
        json={
            "tcg_id": tcg_id,
            "owner_user_id": owner,
            "borrower_user_id": friend,
            "deck_name": f"{tcg_id} Meta Test Deck",
            "deck_cards": ["starter-core", "starter-core", "starter-core", "finisher-ace"],
            "duration_hours": 24,
        },
    )
    assert loan_resp.status_code == 200
    loan_id = loan_resp.json()["loan_id"]

    # Mientras está prestado, el dueño no puede comerciar 'finisher-ace'
    blocked_trade = client.post(
        "/api/v1/social/exchange/trades",
        json={
            "tcg_id": tcg_id,
            "proposer_user_id": owner,
            "recipient_user_id": friend,
            "offered_cards": [{"card_id": "finisher-ace", "quantity": 1, "rarity": "ultra_rare"}],
            "requested_cards": [{"card_id": "starter-core", "quantity": 1, "rarity": "rare"}],
            "enforce_rarity_parity": False,
        },
    )
    assert blocked_trade.status_code == 400

    # Jugable en sala amistosa, rechazado en ranked
    ok_verify = client.post(
        f"/api/v1/social/exchange/loans/{loan_id}/verify",
        json={"borrower_user_id": friend, "match_context": "friendly"},
    ).json()
    assert ok_verify["playable"] is True

    ranked_verify = client.post(
        f"/api/v1/social/exchange/loans/{loan_id}/verify",
        json={"borrower_user_id": friend, "match_context": "ranked"},
    ).json()
    assert ranked_verify["playable"] is False

    # Simular paso de 25 horas: expira automáticamente y libera las cartas del dueño
    future_iso = (datetime.now(timezone.utc) + timedelta(hours=25)).isoformat()
    expired_verify = client.post(
        f"/api/v1/social/exchange/loans/{loan_id}/verify",
        json={
            "borrower_user_id": friend,
            "match_context": "friendly",
            "as_of_iso": future_iso,
        },
    ).json()
    assert expired_verify["playable"] is False
    assert expired_verify["loan_status"] == "expired"

    owner_inv = {
        c["card_id"]: c
        for c in client.get(
            f"/api/v1/social/exchange/inventory/{owner}", params={"tcg_id": tcg_id}
        ).json()["inventory"]
    }
    assert owner_inv["starter-core"]["owned_qty"] == 3
    assert owner_inv["starter-core"]["locked_qty"] == 0
    assert owner_inv["finisher-ace"]["available_qty"] == 1