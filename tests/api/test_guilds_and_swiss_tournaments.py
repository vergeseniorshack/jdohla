# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from card_tcg_ia.api.app import app

client = TestClient(app)


@pytest.mark.parametrize("tcg_id", ["duel_monsters", "pokemon", "magic"])
def test_guild_lgs_creation_membership_and_roles(tcg_id: str) -> None:
    tag = f"LGS{uuid.uuid4().hex[:5]}".upper()
    create_resp = client.post(
        "/api/v1/tournaments/guilds",
        json={
            "name": f"Nexus Store {tcg_id}",
            "tag": tag,
            "kind": "lgs",
            "primary_tcg_id": tcg_id,
            "owner_user_id": "store_owner",
            "region": "latam",
        },
    )
    assert create_resp.status_code == 200
    guild_data = create_resp.json()
    guild_id = guild_data["guild_id"]
    assert guild_data["tag"] == tag
    assert guild_data["member_count"] == 1

    # Tag duplicado debe rechazarse con 400
    dup = client.post(
        "/api/v1/tournaments/guilds",
        json={
            "name": "Clone Guild",
            "tag": tag,
            "kind": "clan",
            "primary_tcg_id": tcg_id,
            "owner_user_id": "other_leader",
        },
    )
    assert dup.status_code == 400

    # Unir jugador y promoverlo a officer
    join_resp = client.post(
        f"/api/v1/tournaments/guilds/{guild_id}/join",
        json={"user_id": "judge_user"},
    )
    assert join_resp.status_code == 200
    assert join_resp.json()["member_count"] == 2

    role_resp = client.post(
        f"/api/v1/tournaments/guilds/{guild_id}/roles",
        json={
            "acting_user_id": "store_owner",
            "target_user_id": "judge_user",
            "new_role": "officer",
        },
    )
    assert role_resp.status_code == 200
    roles = {m["user_id"]: m["role"] for m in role_resp.json()["members"]}
    assert roles["judge_user"] == "officer"


@pytest.mark.parametrize("tcg_id", ["duel_monsters", "pokemon", "magic"])
def test_decklist_lock_legality_guard_and_tamper_detection(tcg_id: str) -> None:
    trn_resp = client.post(
        "/api/v1/tournaments",
        json={
            "tcg_id": tcg_id,
            "name": f"{tcg_id.upper()} Regional Qualifier",
            "organizer_user_id": "to_admin",
            "swiss_rounds": 1,
            "min_deck_size": 4,
            "max_deck_size": 8,
            "max_copies_per_card": 2,
            "banned_cards": ["forbidden-card-01"],
            "rotated_cards": ["rotated-old-01"],
        },
    )
    assert trn_resp.status_code == 200
    tid = trn_resp.json()["tournament_id"]

    # Mazo ilegal: carta baneada + rotada + exceso de copias -> 422
    illegal_reg = client.post(
        f"/api/v1/tournaments/{tid}/register",
        json={
            "user_id": "duelist_a",
            "archetype_name": "Illegal Pile",
            "deck_cards": ["forbidden-card-01", "rotated-old-01", "staple-a", "staple-a", "staple-a"],
        },
    )
    assert illegal_reg.status_code == 422
    assert len(illegal_reg.json()["detail"]["violations"]) == 3

    # Inscribir dos jugadores con mazos válidos
    valid_deck_a = ["engine-1", "engine-1", "tech-2", "finisher-3"]
    valid_deck_b = ["control-1", "control-1", "answer-2", "wincon-3"]

    reg_a = client.post(
        f"/api/v1/tournaments/{tid}/register",
        json={"user_id": "duelist_a", "archetype_name": "Midrange", "deck_cards": valid_deck_a},
    )
    assert reg_a.status_code == 200
    hash_a = reg_a.json()["decklist_hash"]
    assert len(hash_a) == 64

    reg_b = client.post(
        f"/api/v1/tournaments/{tid}/register",
        json={"user_id": "duelist_b", "archetype_name": "Control", "deck_cards": valid_deck_b},
    )
    assert reg_b.status_code == 200

    # Iniciar Ronda 1 activa el Decklist Lock definitivo
    r1 = client.post(f"/api/v1/tournaments/{tid}/next-round")
    assert r1.status_code == 200
    assert r1.json()["status"] == "swiss"

    # Intentar cambiar el mazo con el torneo iniciado debe fallar con 400
    late_swap = client.post(
        f"/api/v1/tournaments/{tid}/register",
        json={"user_id": "duelist_a", "deck_cards": valid_deck_b},
    )
    assert late_swap.status_code == 400

    # Verificación pre-partida: mismo mazo (aunque en otro orden) pasa; alterar 1 carta falla
    ok_check = client.post(
        f"/api/v1/tournaments/{tid}/verify-deck",
        json={"user_id": "duelist_a", "presented_deck_cards": list(reversed(valid_deck_a))},
    ).json()
    assert ok_check["verified"] is True

    tampered_check = client.post(
        f"/api/v1/tournaments/{tid}/verify-deck",
        json={
            "user_id": "duelist_a",
            "presented_deck_cards": ["engine-1", "engine-1", "tech-2", "sideboard-sneak"],
        },
    ).json()
    assert tampered_check["verified"] is False
    assert tampered_check["status"] == "decklist_tampered"


@pytest.mark.parametrize("tcg_id", ["duel_monsters", "pokemon", "magic"])
def test_full_swiss_omw_tiebreakers_idempotent_report_and_top_cut(tcg_id: str) -> None:
    tag = f"CLN{uuid.uuid4().hex[:5]}".upper()
    guild_id = client.post(
        "/api/v1/tournaments/guilds",
        json={
            "name": f"Champions Clan {tcg_id}",
            "tag": tag,
            "kind": "clan",
            "primary_tcg_id": tcg_id,
            "owner_user_id": "p1",
        },
    ).json()["guild_id"]

    tid = client.post(
        "/api/v1/tournaments",
        json={
            "tcg_id": tcg_id,
            "guild_id": guild_id,
            "name": f"Championship {tcg_id}",
            "organizer_user_id": "p1",
            "swiss_rounds": 2,
            "top_cut_size": 2,
            "min_deck_size": 4,
            "max_deck_size": 8,
            "max_copies_per_card": 4,
        },
    ).json()["tournament_id"]

    archetypes = {"p1": "Aggro", "p2": "Aggro", "p3": "Combo", "p4": "Control"}
    for pid, arch in archetypes.items():
        r = client.post(
            f"/api/v1/tournaments/{tid}/register",
            json={
                "user_id": pid,
                "archetype_name": arch,
                "deck_cards": ["staple-core", "staple-core", f"{arch.lower()}-1", f"{arch.lower()}-2"],
            },
        )
        assert r.status_code == 200

    # Ronda 1 Suiza: (p1 vs p2) y (p3 vs p4)
    r1 = client.post(f"/api/v1/tournaments/{tid}/next-round").json()
    r1_pairs = r1["pairings"]
    assert len(r1_pairs) == 2

    # Reportar Mesa 1 (2-0) y verificar replay idempotente + bloqueo de conflicto (409)
    m1_id = r1_pairs[0]["pairing_id"]
    rep1 = client.post(
        f"/api/v1/tournaments/{tid}/pairings/{m1_id}/report",
        json={"player1_games": 2, "player2_games": 0},
    )
    assert rep1.status_code == 200
    assert rep1.json()["idempotent_replay"] is False

    rep1_dup = client.post(
        f"/api/v1/tournaments/{tid}/pairings/{m1_id}/report",
        json={"player1_games": 2, "player2_games": 0},
    )
    assert rep1_dup.status_code == 200
    assert rep1_dup.json()["idempotent_replay"] is True

    rep1_conflict = client.post(
        f"/api/v1/tournaments/{tid}/pairings/{m1_id}/report",
        json={"player1_games": 0, "player2_games": 2},
    )
    assert rep1_conflict.status_code == 409

    # Reportar Mesa 2 (2-1)
    m2_id = r1_pairs[1]["pairing_id"]
    client.post(
        f"/api/v1/tournaments/{tid}/pairings/{m2_id}/report",
        json={"player1_games": 2, "player2_games": 1},
    )

    # Ronda 2 Suiza: sin revanchas respecto a Ronda 1
    r1_sets = {frozenset((p["player1_user_id"], p["player2_user_id"])) for p in r1_pairs}
    r2 = client.post(f"/api/v1/tournaments/{tid}/next-round").json()
    r2_pairs = r2["pairings"]
    r2_sets = {frozenset((p["player1_user_id"], p["player2_user_id"])) for p in r2_pairs}
    assert r1_sets.isdisjoint(r2_sets)

    for p in r2_pairs:
        client.post(
            f"/api/v1/tournaments/{tid}/pairings/{p['pairing_id']}/report",
            json={"player1_games": 2, "player2_games": 0},
        )

    standings = client.get(f"/api/v1/tournaments/{tid}/standings").json()["standings"]
    assert standings[0]["match_points"] == 6
    expected_floor = 0.25 if tcg_id == "pokemon" else 0.33
    assert standings[-1]["omw_pct"] >= expected_floor

    # Avanzar a Top Cut (Final entre Seed #1 y Seed #2)
    tc_round = client.post(f"/api/v1/tournaments/{tid}/next-round").json()
    assert tc_round["status"] == "top_cut"
    assert len(tc_round["pairings"]) == 1
    final_pairing = tc_round["pairings"][0]
    assert {final_pairing["player1_user_id"], final_pairing["player2_user_id"]} == {
        standings[0]["user_id"],
        standings[1]["user_id"],
    }

    # Reportar la final corona automáticamente al campeón y actualiza el clan
    final_rep = client.post(
        f"/api/v1/tournaments/{tid}/pairings/{final_pairing['pairing_id']}/report",
        json={"player1_games": 2, "player2_games": 1},
    ).json()
    assert final_rep["tournament_status"] == "completed"
    assert final_rep["champion_user_id"] == final_pairing["player1_user_id"]

    meta = client.get(f"/api/v1/tournaments/{tid}/metagame").json()
    assert meta["total_registered_decks"] == 4
    assert meta["champion_user_id"] == final_pairing["player1_user_id"]
    assert len(meta["archetype_breakdown"]) == 3


def test_odd_player_swiss_bye_rotation() -> None:
    tid = client.post(
        "/api/v1/tournaments",
        json={
            "tcg_id": "magic",
            "name": "3-Player Pod Bye Test",
            "organizer_user_id": "u1",
            "swiss_rounds": 2,
            "top_cut_size": 0,
            "min_deck_size": 4,
            "max_deck_size": 8,
        },
    ).json()["tournament_id"]

    for uid in ("u1", "u2", "u3"):
        client.post(
            f"/api/v1/tournaments/{tid}/register",
            json={"user_id": uid, "deck_cards": ["island", "island", "opt", "counterspell"]},
        )

    r1 = client.post(f"/api/v1/tournaments/{tid}/next-round").json()["pairings"]
    r1_bye = next(p for p in r1 if p["is_bye"])
    r1_live = next(p for p in r1 if not p["is_bye"])
    assert r1_bye["status"] == "completed"

    client.post(
        f"/api/v1/tournaments/{tid}/pairings/{r1_live['pairing_id']}/report",
        json={"player1_games": 2, "player2_games": 0},
    )

    r2 = client.post(f"/api/v1/tournaments/{tid}/next-round").json()["pairings"]
    r2_bye = next(p for p in r2 if p["is_bye"])
    # El BYE de la Ronda 2 debe asignarse a un jugador distinto al de la Ronda 1
    assert r2_bye["player1_user_id"] != r1_bye["player1_user_id"]