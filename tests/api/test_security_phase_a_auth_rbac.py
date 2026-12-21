from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from card_tcg_ia.api.app import app
from card_tcg_ia.api.infra.security_guard import create_hs256_access_token

client = TestClient(app)


def _auth_headers(user_id: str, roles: list[str] | None = None, *, expired: bool = False) -> dict[str, str]:
    ttl = -10 if expired else 3600
    token = create_hs256_access_token(user_id=user_id, roles=roles or ["player"], expires_in_seconds=ttl)
    return {"Authorization": f"Bearer {token}", "X-Enforce-Auth": "true"}


def test_strict_auth_rejects_missing_tampered_or_expired_jwt() -> None:
    # 1) Sin token en modo estricto -> 401
    no_tok = client.post(
        "/api/v1/social/exchange/inventory",
        headers={"X-Enforce-Auth": "true"},
        json={
            "user_id": "alice",
            "tcg_id": "magic",
            "cards": [{"card_id": "bolt", "quantity": 1, "rarity": "common"}],
        },
    )
    assert no_tok.status_code == 401

    # 2) Token adulterado -> 401
    good_token = create_hs256_access_token(user_id="alice")
    tampered = good_token[:-4] + "XXXX"
    bad_sig = client.post(
        "/api/v1/social/exchange/inventory",
        headers={"Authorization": f"Bearer {tampered}"},
        json={
            "user_id": "alice",
            "tcg_id": "magic",
            "cards": [{"card_id": "bolt", "quantity": 1, "rarity": "common"}],
        },
    )
    assert bad_sig.status_code == 401

    # 3) Token expirado -> 401
    exp_resp = client.post(
        "/api/v1/social/exchange/inventory",
        headers=_auth_headers("alice", expired=True),
        json={
            "user_id": "alice",
            "tcg_id": "magic",
            "cards": [{"card_id": "bolt", "quantity": 1, "rarity": "common"}],
        },
    )
    assert exp_resp.status_code == 401


def test_p2p_escrow_anti_spoofing_and_as_of_iso_lockdown() -> None:
    suffix = uuid.uuid4().hex[:6]
    alice = f"sec_alice_{suffix}"
    bob = f"sec_bob_{suffix}"
    mallory = f"sec_mallory_{suffix}"

    # Mallory intenta modificar el inventario de Alice -> 403
    spoof_inv = client.post(
        "/api/v1/social/exchange/inventory",
        headers=_auth_headers(mallory),
        json={
            "user_id": alice,
            "tcg_id": "duel_monsters",
            "cards": [{"card_id": "blue-eyes", "quantity": 1, "rarity": "ultra_rare"}],
        },
    )
    assert spoof_inv.status_code == 403

    # Alice y Bob cargan su propio inventario legítimamente
    assert (
        client.post(
            "/api/v1/social/exchange/inventory",
            headers=_auth_headers(alice),
            json={
                "user_id": alice,
                "tcg_id": "duel_monsters",
                "cards": [{"card_id": "blue-eyes", "quantity": 1, "rarity": "ultra_rare"}],
            },
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/social/exchange/inventory",
            headers=_auth_headers(bob),
            json={
                "user_id": bob,
                "tcg_id": "duel_monsters",
                "cards": [{"card_id": "dark-magician", "quantity": 1, "rarity": "ultra_rare"}],
            },
        ).status_code
        == 200
    )

    offer_id = client.post(
        "/api/v1/social/exchange/trades",
        headers=_auth_headers(alice),
        json={
            "tcg_id": "duel_monsters",
            "proposer_user_id": alice,
            "recipient_user_id": bob,
            "offered_cards": [{"card_id": "blue-eyes", "quantity": 1, "rarity": "ultra_rare"}],
            "requested_cards": [{"card_id": "dark-magician", "quantity": 1, "rarity": "ultra_rare"}],
        },
    ).json()["offer_id"]

    # Mallory intenta aceptar haciéndose pasar por Bob -> 403
    hijack = client.post(
        f"/api/v1/social/exchange/trades/{offer_id}/accept",
        headers=_auth_headers(mallory),
        json={"acting_user_id": bob},
    )
    assert hijack.status_code == 403

    # Bob (jugador normal) intenta inyectar as_of_iso manipulado -> 403
    clock_tamper = client.post(
        f"/api/v1/social/exchange/trades/{offer_id}/accept",
        headers=_auth_headers(bob),
        json={"acting_user_id": bob, "as_of_iso": "2099-01-01T00:00:00+00:00"},
    )
    assert clock_tamper.status_code == 403


def test_draft_fog_of_war_prevents_pack_peeking_and_unauthorized_start() -> None:
    suffix = uuid.uuid4().hex[:6]
    host = f"draft_host_{suffix}"
    guest = f"draft_guest_{suffix}"

    room = client.post(
        "/api/v1/draft/rooms",
        headers=_auth_headers(host),
        json={
            "tcg_id": "magic",
            "host_user_id": host,
            "mode": "cube_draft",
            "max_seats": 2,
            "packs_per_player": 1,
            "pack_size": 3,
        },
    ).json()
    room_id = room["room_id"]

    client.post(
        f"/api/v1/draft/rooms/{room_id}/join",
        headers=_auth_headers(guest),
        json={"user_id": guest},
    )

    # Guest intenta iniciar la sala sin ser host -> 403
    unauth_start = client.post(
        f"/api/v1/draft/rooms/{room_id}/start",
        headers=_auth_headers(guest),
        json={"rng_seed": 10},
    )
    assert unauth_start.status_code == 403

    # Host inicia la sala -> 200
    started = client.post(
        f"/api/v1/draft/rooms/{room_id}/start",
        headers=_auth_headers(host),
        json={"rng_seed": 10},
    )
    assert started.status_code == 200

    # Guest intenta espiar el sobre de Host vía query param -> 403
    peek_attempt = client.get(
        f"/api/v1/draft/rooms/{room_id}",
        params={"viewer_user_id": host},
        headers=_auth_headers(guest),
    )
    assert peek_attempt.status_code == 403

    # Vista pública sin viewer_user_id no filtra las cartas privadas de ningún asiento
    spectator_view = client.get(f"/api/v1/draft/rooms/{room_id}").json()
    for seat in spectator_view["seats"]:
        assert seat["active_pack_count"] == 3
        assert seat["active_pack"] == []


def test_replay_fog_of_war_redacts_opponent_private_zones() -> None:
    duel = client.post("/api/v1/duels", json={"tcg_id": "pokemon"}).json()
    game_id = duel["game_id"]

    # Un jugador autenticado consulta el step 0: las manos/mazos rivales aparecen redactadas
    step_resp = client.get(
        f"/api/v1/duels/{game_id}/replay/steps/0",
        headers=_auth_headers("spectator_user"),
    )
    assert step_resp.status_code == 200
    players = step_resp.json()["state_snapshot"].get("players", {})
    for pdata in players.values():
        hand_zone = pdata.get("zones", {}).get("hand", {})
        cards = hand_zone.get("cards", []) if isinstance(hand_zone, dict) else hand_zone
        for c in cards:
            assert c == {"hidden": True}


def test_tournament_rbac_blocks_unauthorized_round_advance_and_match_report() -> None:
    suffix = uuid.uuid4().hex[:6]
    organizer = f"to_{suffix}"
    p1 = f"p1_{suffix}"
    p2 = f"p2_{suffix}"
    outsider = f"outsider_{suffix}"

    tid = client.post(
        "/api/v1/tournaments",
        headers=_auth_headers(organizer),
        json={
            "tcg_id": "pokemon",
            "name": "Secured Cup",
            "organizer_user_id": organizer,
            "swiss_rounds": 1,
            "min_deck_size": 4,
            "max_deck_size": 8,
        },
    ).json()["tournament_id"]

    deck = ["pikachu", "pikachu", "ultra-ball", "basic_lightning_energy"]
    client.post(
        f"/api/v1/tournaments/{tid}/register",
        headers=_auth_headers(p1),
        json={"user_id": p1, "deck_cards": deck},
    )
    client.post(
        f"/api/v1/tournaments/{tid}/register",
        headers=_auth_headers(p2),
        json={"user_id": p2, "deck_cards": deck},
    )

    # Un jugador normal (p1) no puede forzar el avance de ronda -> 403
    bad_advance = client.post(
        f"/api/v1/tournaments/{tid}/next-round",
        headers=_auth_headers(p1),
    )
    assert bad_advance.status_code == 403

    # El organizador avanza a Ronda 1 -> 200
    r1 = client.post(
        f"/api/v1/tournaments/{tid}/next-round",
        headers=_auth_headers(organizer),
    )
    assert r1.status_code == 200
    pairing_id = r1.json()["pairings"][0]["pairing_id"]

    # Un tercero fuera de la mesa (outsider) intenta reportar el resultado -> 403
    bad_report = client.post(
        f"/api/v1/tournaments/{tid}/pairings/{pairing_id}/report",
        headers=_auth_headers(outsider),
        json={"player1_games": 2, "player2_games": 0},
    )
    assert bad_report.status_code == 403

    # El jugador sentado en la mesa (p1) sí puede reportar -> 200
    ok_report = client.post(
        f"/api/v1/tournaments/{tid}/pairings/{pairing_id}/report",
        headers=_auth_headers(p1),
        json={"player1_games": 2, "player2_games": 0},
    )
    assert ok_report.status_code == 200