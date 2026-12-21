# free signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from card_tcg_ia.api.app import app

client = TestClient(app)


def test_concurrent_escrow_double_spend_race_allows_only_one_lock() -> None:
    suffix = uuid.uuid4().hex[:6]
    alice = f"race_alice_{suffix}"
    recipients = [f"race_bob_{i}_{suffix}" for i in range(8)]

    # Alice tiene exactamente 1 copia Ultra Rare disponible
    setup = client.post(
        "/api/v1/social/exchange/inventory",
        json={
            "user_id": alice,
            "tcg_id": "duel_monsters",
            "cards": [{"card_id": "singleton-ace", "quantity": 1, "rarity": "ultra_rare"}],
        },
    )
    assert setup.status_code == 200

    def _attempt_offer(rec_user: str) -> int:
        with TestClient(app) as local_client:
            resp = local_client.post(
                "/api/v1/social/exchange/trades",
                json={
                    "tcg_id": "duel_monsters",
                    "proposer_user_id": alice,
                    "recipient_user_id": rec_user,
                    "offered_cards": [
                        {"card_id": "singleton-ace", "quantity": 1, "rarity": "ultra_rare"}
                    ],
                    "requested_cards": [
                        {"card_id": "peer-card", "quantity": 1, "rarity": "ultra_rare"}
                    ],
                    "enforce_rarity_parity": True,
                },
            )
            return resp.status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(_attempt_offer, recipients))

    assert statuses.count(200) == 1
    assert statuses.count(400) == 7

    inv = client.get(
        f"/api/v1/social/exchange/inventory/{alice}",
        params={"tcg_id": "duel_monsters"},
    ).json()["inventory"][0]
    assert inv["owned_qty"] == 1
    assert inv["locked_qty"] == 1
    assert inv["available_qty"] == 0


def test_concurrent_trade_acceptance_settles_once_without_duplication() -> None:
    suffix = uuid.uuid4().hex[:6]
    alice = f"acc_alice_{suffix}"
    bob = f"acc_bob_{suffix}"

    client.post(
        "/api/v1/social/exchange/inventory",
        json={
            "user_id": alice,
            "tcg_id": "magic",
            "cards": [{"card_id": "black-lotus-proxy", "quantity": 1, "rarity": "mythic"}],
        },
    )
    client.post(
        "/api/v1/social/exchange/inventory",
        json={
            "user_id": bob,
            "tcg_id": "magic",
            "cards": [{"card_id": "mox-sapphire-proxy", "quantity": 1, "rarity": "mythic"}],
        },
    )

    offer_id = client.post(
        "/api/v1/social/exchange/trades",
        json={
            "tcg_id": "magic",
            "proposer_user_id": alice,
            "recipient_user_id": bob,
            "offered_cards": [
                {"card_id": "black-lotus-proxy", "quantity": 1, "rarity": "mythic"}
            ],
            "requested_cards": [
                {"card_id": "mox-sapphire-proxy", "quantity": 1, "rarity": "mythic"}
            ],
        },
    ).json()["offer_id"]

    def _attempt_accept(_idx: int) -> int:
        with TestClient(app) as local_client:
            r = local_client.post(
                f"/api/v1/social/exchange/trades/{offer_id}/accept",
                json={"acting_user_id": bob},
            )
            return r.status_code

    with ThreadPoolExecutor(max_workers=6) as pool:
        statuses = list(pool.map(_attempt_accept, range(6)))

    assert statuses.count(200) == 1
    assert statuses.count(400) == 5

    bob_inv = {
        c["card_id"]: c
        for c in client.get(
            f"/api/v1/social/exchange/inventory/{bob}", params={"tcg_id": "magic"}
        ).json()["inventory"]
    }
    assert bob_inv["black-lotus-proxy"]["owned_qty"] == 1
    assert bob_inv["black-lotus-proxy"]["locked_qty"] == 0


def test_idempotency_key_replay_conflict_and_strict_requirement() -> None:
    suffix = uuid.uuid4().hex[:6]
    alice = f"idem_alice_{suffix}"
    bob = f"idem_bob_{suffix}"

    client.post(
        "/api/v1/social/exchange/inventory",
        json={
            "user_id": alice,
            "tcg_id": "pokemon",
            "cards": [{"card_id": "charizard-ex", "quantity": 2, "rarity": "ultra_rare"}],
        },
    )

    # 1) Si se exige Idempotency-Key y no se envía -> 400
    missing_key = client.post(
        "/api/v1/social/exchange/trades",
        headers={"X-Require-Idempotency": "true"},
        json={
            "tcg_id": "pokemon",
            "proposer_user_id": alice,
            "recipient_user_id": bob,
            "offered_cards": [{"card_id": "charizard-ex", "quantity": 1, "rarity": "ultra_rare"}],
            "requested_cards": [{"card_id": "lugia-ex", "quantity": 1, "rarity": "ultra_rare"}],
        },
    )
    assert missing_key.status_code == 400

    # 2) Primera ejecución con Idempotency-Key -> X-Idempotent-Replay: false
    idem_key = f"trade-key-{suffix}"
    payload = {
        "tcg_id": "pokemon",
        "proposer_user_id": alice,
        "recipient_user_id": bob,
        "offered_cards": [{"card_id": "charizard-ex", "quantity": 1, "rarity": "ultra_rare"}],
        "requested_cards": [{"card_id": "lugia-ex", "quantity": 1, "rarity": "ultra_rare"}],
    }
    first = client.post(
        "/api/v1/social/exchange/trades",
        headers={"Idempotency-Key": idem_key, "X-Require-Idempotency": "true"},
        json=payload,
    )
    assert first.status_code == 200
    assert first.headers.get("x-idempotent-replay") == "false"
    first_offer_id = first.json()["offer_id"]

    # 3) Reintento exacto con la misma Idempotency-Key -> mismo offer_id y sin doble bloqueo
    replay = client.post(
        "/api/v1/social/exchange/trades",
        headers={"Idempotency-Key": idem_key},
        json=payload,
    )
    assert replay.status_code == 200
    assert replay.headers.get("x-idempotent-replay") == "true"
    assert replay.json()["offer_id"] == first_offer_id

    inv = client.get(
        f"/api/v1/social/exchange/inventory/{alice}", params={"tcg_id": "pokemon"}
    ).json()["inventory"][0]
    assert inv["locked_qty"] == 1

    # 4) Reutilizar la misma Idempotency-Key con un payload distinto -> 409 Conflict
    altered_payload = {
        **payload,
        "note": "Mutated payload under same idempotency key",
    }
    conflict = client.post(
        "/api/v1/social/exchange/trades",
        headers={"Idempotency-Key": idem_key},
        json=altered_payload,
    )
    assert conflict.status_code == 409


def test_payload_bounds_and_control_char_injection_rejected() -> None:
    # 1) Mazo sobredimensionado (> 250 cartas) en préstamos -> 422
    huge_deck = [f"card-{i}" for i in range(300)]
    oversized = client.post(
        "/api/v1/social/exchange/loans",
        json={
            "tcg_id": "magic",
            "owner_user_id": "owner_1",
            "borrower_user_id": "friend_1",
            "deck_name": "DoS Pile",
            "deck_cards": huge_deck,
        },
    )
    assert oversized.status_code == 422

    # 2) Expansión masiva en Deck Lab (5 entradas x 90 copias = 450 cartas > 250) -> 400
    expanded_dos = client.post(
        "/api/v1/deck-lab/analyze",
        json={
            "tcg_id": "magic",
            "cards": [
                {"card_id": f"bulk-{i}", "quantity": 90, "role": "land", "cost": 0}
                for i in range(5)
            ],
        },
    )
    assert expanded_dos.status_code == 400

    # 3) Inyección de byte nulo / carácter de control en card_id -> 400
    null_byte = client.post(
        "/api/v1/social/exchange/inventory",
        json={
            "user_id": "clean_user",
            "tcg_id": "duel_monsters",
            "cards": [{"card_id": "blue-eyes\x00inject", "quantity": 1, "rarity": "rare"}],
        },
    )
    assert null_byte.status_code == 400