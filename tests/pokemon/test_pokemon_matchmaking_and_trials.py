from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from card_tcg_ia.api.app import app
from card_tcg_ia.api.routers.pokemon.pokemon_matchmaking_router import POKEMON_MATCHMAKING_SERVICE
from card_tcg_ia.api.routers.pokemon.pokemon_progression_router import POKEMON_PROGRESSION_SERVICE


def _reg_trainer(client: TestClient, prefix: str) -> dict:
    s = uuid4().hex[:8]
    res = client.post(
        "/api/v1/auth/register",
        json={
            "alias": f"{prefix}_{s}",
            "first_name": "Trainer",
            "last_name": "League",
            "nationality": "CO",
            "birth_date": "1998-03-12",
            "email": f"{prefix}+{s}@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
            "preferred_tcgs": ["pokemon"],
            "terms_accepted": True,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_pokemon_pvp_ranked_arceus_promotion_and_solo_trials() -> None:
    client = TestClient(app)
    p1 = _reg_trainer(client, "red")
    p2 = _reg_trainer(client, "blue")
    h1 = {"Authorization": f"Bearer {p1['access_token']}"}
    h2 = {"Authorization": f"Bearer {p2['access_token']}"}
    id1 = p1["user"]["user_id"]
    id2 = p2["user"]["user_id"]

    # 1. En Nivel 1, Ranked está bloqueado (403) y Solo Trial Master también (403)
    assert (
        client.post(
            "/api/v1/matchmaking/pokemon/queue",
            headers=h1,
            json={"mode": "ranked", "match_format": "standard"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/matchmaking/pokemon/solo-trials/start",
            headers=h1,
            json={"trainer_boss_id": "leon_charizard", "difficulty": "master"},
        ).status_code
        == 403
    )

    # 2. Solo Trial Beginner sí está disponible desde Nivel 1 (formato Pocket = 3 premios)
    trial_room = client.post(
        "/api/v1/matchmaking/pokemon/solo-trials/start",
        headers=h1,
        json={"trainer_boss_id": "misty_starmie", "difficulty": "beginner", "match_format": "pocket"},
    )
    assert trial_room.status_code == 200
    assert trial_room.json()["prize_target"] == 3

    t_done = client.post(
        f"/api/v1/matchmaking/pokemon/rooms/{trial_room.json()['room_id']}/complete",
        headers=h1,
        json={"winner_user_id": id1, "winner_prizes_taken": 3, "loser_prizes_taken": 1},
    )
    assert t_done.status_code == 200
    assert t_done.json()["results"][id1]["trial_bonus"]["pack_hourglasses"] == 2

    # 3. Subir ambos entrenadores a Nivel 10 para habilitar Ranked Ladder y Master Trials
    POKEMON_PROGRESSION_SERVICE._ensure_profile(id1)["trainer_level"] = 10
    POKEMON_PROGRESSION_SERVICE._ensure_profile(id2)["trainer_level"] = 10

    # 4. Posicionar a P1 en Master League a 30 pts de Arceus League (1570 -> +40 victoria = 1610 -> Arceus League!)
    rk1 = POKEMON_MATCHMAKING_SERVICE._ensure_ranked_dict(id1)
    rk1["league"] = "Master League"
    rk1["league_points"] = 1570

    q1 = client.post(
        "/api/v1/matchmaking/pokemon/queue",
        headers=h1,
        json={"mode": "ranked", "match_format": "standard"},
    )
    assert q1.status_code == 200
    assert q1.json()["status"] == "searching"

    q2 = client.post(
        "/api/v1/matchmaking/pokemon/queue",
        headers=h2,
        json={"mode": "ranked", "match_format": "standard"},
    )
    assert q2.status_code == 200
    assert q2.json()["status"] == "matched"
    pvp_room_id = q2.json()["room"]["room_id"]

    done = client.post(
        f"/api/v1/matchmaking/pokemon/rooms/{pvp_room_id}/complete",
        headers=h1,
        json={"winner_user_id": id1, "winner_prizes_taken": 6, "loser_prizes_taken": 2},
    )
    assert done.status_code == 200
    rk_up = done.json()["results"][id1]["ranked_update"]
    assert rk_up["promoted"] is True
    assert rk_up["current_league"] == "Arceus League"
    assert rk_up["arceus_bonus_crystals"] == 250

    # 5. En Nivel 10 puede retar y vencer a Leon en dificultad Master (+12 Pack Hourglasses y +250 Trade Credits)
    master_room = client.post(
        "/api/v1/matchmaking/pokemon/solo-trials/start",
        headers=h1,
        json={"trainer_boss_id": "leon_charizard", "difficulty": "master", "match_format": "standard"},
    ).json()
    m_done = client.post(
        f"/api/v1/matchmaking/pokemon/rooms/{master_room['room_id']}/complete",
        headers=h1,
        json={"winner_user_id": id1, "winner_prizes_taken": 6},
    ).json()
    assert m_done["results"][id1]["trial_bonus"]["pack_hourglasses"] == 12