from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from card_tcg_ia.api.app import app
from card_tcg_ia.api.routers.magic.magic_matchmaking_router import MAGIC_MATCHMAKING_SERVICE
from card_tcg_ia.api.routers.magic.magic_progression_router import MAGIC_PROGRESSION_SERVICE


def _reg_pw(client: TestClient, prefix: str) -> dict:
    s = uuid4().hex[:8]
    res = client.post(
        "/api/v1/auth/register",
        json={
            "alias": f"{prefix}_{s}",
            "first_name": "Planeswalker",
            "last_name": "Arena",
            "nationality": "CO",
            "birth_date": "1993-06-21",
            "email": f"{prefix}+{s}@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
            "preferred_tcgs": ["magic"],
            "terms_accepted": True,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_magic_bo1_bo3_brawl_mythic_leaderboard_and_sparky_challenges() -> None:
    client = TestClient(app)
    p1 = _reg_pw(client, "chandra")
    p2 = _reg_pw(client, "liliana")
    h1 = {"Authorization": f"Bearer {p1['access_token']}"}
    h2 = {"Authorization": f"Bearer {p2['access_token']}"}
    id1 = p1["user"]["user_id"]
    id2 = p2["user"]["user_id"]

    # 1. En Nivel 1, Ranked Constructed (Nv. 4) y Brawl Commander (Nv. 6) están bloqueados (403)
    assert (
        client.post(
            "/api/v1/matchmaking/magic/queue",
            headers=h1,
            json={"mode": "ranked", "match_format": "standard_bo1"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/matchmaking/magic/queue",
            headers=h1,
            json={"mode": "play", "match_format": "brawl_commander"},
        ).status_code
        == 403
    )

    # 2. Color Challenge contra IA sí está abierto en Nivel 1 y otorga +1 Uncommon Wildcard al ganar
    bot_room = client.post(
        "/api/v1/matchmaking/magic/bot-challenges/start",
        headers=h1,
        json={"challenge_id": "red_inferno", "difficulty": "color_challenge"},
    )
    assert bot_room.status_code == 200
    b_done = client.post(
        f"/api/v1/matchmaking/magic/rooms/{bot_room.json()['room_id']}/complete",
        headers=h1,
        json={"winner_user_id": id1},
    )
    assert b_done.status_code == 200
    assert b_done.json()["results"][id1]["bot_bonus"]["uncommon_wildcard"] == 1

    # 3. Subir ambos a Nivel 10 para habilitar Ranked Bo3, Brawl (25 vidas) y Nicol Bolas Boss
    MAGIC_PROGRESSION_SERVICE._ensure_profile(id1)["spark_level"] = 10
    MAGIC_PROGRESSION_SERVICE._ensure_profile(id2)["spark_level"] = 10

    # Probar emparejamiento Brawl en cola Play (verifica 25 vidas iniciales)
    client.post(
        "/api/v1/matchmaking/magic/queue",
        headers=h1,
        json={"mode": "play", "match_format": "brawl_commander"},
    )
    brawl_match = client.post(
        "/api/v1/matchmaking/magic/queue",
        headers=h2,
        json={"mode": "play", "match_format": "brawl_commander"},
    ).json()
    assert brawl_match["status"] == "matched"
    assert brawl_match["room"]["starting_life"] == 25

    # 4. Posicionar a P1 en Diamond 1 con 4/6 Pips y MMR alto -> una victoria Traditional Bo3 (+2 Pips) lo asciende directo a Mythic #Rank!
    rk1 = MAGIC_MATCHMAKING_SERVICE._ensure_ranked_dict(id1)
    rk1["tier"] = "Diamond"
    rk1["division"] = 1
    rk1["pips"] = 4
    rk1["rank_label"] = "Diamond 1"
    rk1["mmr"] = 1760

    client.post(
        "/api/v1/matchmaking/magic/queue",
        headers=h1,
        json={"mode": "ranked", "match_format": "standard_bo3"},
    )
    bo3_match = client.post(
        "/api/v1/matchmaking/magic/queue",
        headers=h2,
        json={"mode": "ranked", "match_format": "standard_bo3"},
    ).json()
    assert bo3_match["room"]["best_of"] == 3

    mythic_done = client.post(
        f"/api/v1/matchmaking/magic/rooms/{bo3_match['room']['room_id']}/complete",
        headers=h1,
        json={"winner_user_id": id1, "winner_life_remaining": 20},
    )
    assert mythic_done.status_code == 200
    rk_up = mythic_done.json()["results"][id1]["ranked_update"]
    assert rk_up["promoted"] is True
    assert rk_up["current_rank"].startswith("Mythic #")
    assert rk_up["mythic_bonus_gems"] == 300