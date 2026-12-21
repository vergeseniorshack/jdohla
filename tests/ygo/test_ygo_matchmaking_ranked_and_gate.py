# free signals: https://194-242-56-10.sslip.io/m/gh
﻿from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from card_tcg_ia.api.app import app
from card_tcg_ia.api.routers.ygo.ygo_matchmaking_router import YGO_MATCHMAKING_SERVICE
from card_tcg_ia.api.routers.ygo.ygo_progression_router import YGO_PROGRESSION_SERVICE


def _reg_player(client: TestClient, alias_prefix: str) -> dict:
    s = uuid4().hex[:8]
    res = client.post(
        "/api/v1/auth/register",
        json={
            "alias": f"{alias_prefix}_{s}",
            "first_name": "Duelist",
            "last_name": "Online",
            "nationality": "CO",
            "birth_date": "1997-05-10",
            "email": f"{alias_prefix}+{s}@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
            "preferred_tcgs": ["duel_monsters"],
            "terms_accepted": True,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_ygo_casual_ranked_matchmaking_kog_promotion_and_ai_gate() -> None:
    client = TestClient(app)
    p1 = _reg_player(client, "atem")
    p2 = _reg_player(client, "seto")
    h1 = {"Authorization": f"Bearer {p1['access_token']}"}
    h2 = {"Authorization": f"Bearer {p2['access_token']}"}
    id1 = p1["user"]["user_id"]
    id2 = p2["user"]["user_id"]

    # 1. En Fase 1, Ranked PvP está bloqueado (403) y Portal Nv. 40 también (403)
    assert (
        client.post(
            "/api/v1/matchmaking/duel_monsters/queue",
            headers=h1,
            json={"mode": "ranked", "duel_format": "speed_duel"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/matchmaking/duel_monsters/gate/challenge",
            headers=h1,
            json={"legendary_duelist_id": "seto_kaiba", "gate_level": 40},
        ).status_code
        == 403
    )

    # 2. Portal Nv. 10 sí está disponible desde Fase 1; descuenta llaves y liquida recompensas
    gate_room = client.post(
        "/api/v1/matchmaking/duel_monsters/gate/challenge",
        headers=h1,
        json={"legendary_duelist_id": "seto_kaiba", "gate_level": 10, "reward_multiplier": 2},
    )
    assert gate_room.status_code == 200
    g_room_id = gate_room.json()["room_id"]

    gate_done = client.post(
        f"/api/v1/matchmaking/duel_monsters/rooms/{g_room_id}/complete",
        headers=h1,
        json={"winner_user_id": id1, "turns_taken": 3, "max_single_damage": 3500},
    )
    assert gate_done.status_code == 200
    assert gate_done.json()["results"][id1]["outcome"] == "win"

    # 3. Subir ambos jugadores a Fase 4 para habilitar Ranked PvP
    YGO_PROGRESSION_SERVICE._ensure_profile(id1)["stage"] = 10
    YGO_PROGRESSION_SERVICE._ensure_profile(id2)["stage"] = 10

    # 4. Emparejamiento Ranked PvP entre P1 y P2 + ascenso de Rookie 1 -> Rookie 2 tras 2 victorias
    for _ in range(2):
        q1 = client.post(
            "/api/v1/matchmaking/duel_monsters/queue",
            headers=h1,
            json={"mode": "ranked", "duel_format": "speed_duel"},
        )
        assert q1.status_code == 200
        assert q1.json()["status"] == "searching"

        q2 = client.post(
            "/api/v1/matchmaking/duel_monsters/queue",
            headers=h2,
            json={"mode": "ranked", "duel_format": "speed_duel"},
        )
        assert q2.status_code == 200
        assert q2.json()["status"] == "matched"
        room_id = q2.json()["room"]["room_id"]

        done = client.post(
            f"/api/v1/matchmaking/duel_monsters/rooms/{room_id}/complete",
            headers=h1,
            json={"winner_user_id": id1, "turns_taken": 4},
        )
        assert done.status_code == 200

    rk_p1 = client.get("/api/v1/matchmaking/duel_monsters/ranked", headers=h1).json()
    assert rk_p1["rank_label"] == "Rookie 2"

    # 5. Probar racha de ascenso en Legend 3 (4 victorias previas + 1 victoria = 5 seguidas -> King of Games!)
    rk_internal = YGO_MATCHMAKING_SERVICE._ensure_ranked_dict(id1)
    rk_internal["tier"] = "Legend"
    rk_internal["division"] = 3
    rk_internal["rank_label"] = "Legend 3"
    rk_internal["ranked_win_streak"] = 4

    client.post(
        "/api/v1/matchmaking/duel_monsters/queue",
        headers=h1,
        json={"mode": "ranked", "duel_format": "master_duel"},
    )
    kog_match = client.post(
        "/api/v1/matchmaking/duel_monsters/queue",
        headers=h2,
        json={"mode": "ranked", "duel_format": "master_duel"},
    ).json()
    kog_done = client.post(
        f"/api/v1/matchmaking/duel_monsters/rooms/{kog_match['room']['room_id']}/complete",
        headers=h1,
        json={"winner_user_id": id1, "lp_remaining": 8000},
    )
    assert kog_done.status_code == 200
    rk_final = kog_done.json()["results"][id1]["ranked_update"]
    assert rk_final["promoted"] is True
    assert rk_final["current_rank"] == "King of Games"
    assert rk_final["kog_bonus_gems"] == 200

    # 6. En Fase 10 también puede retar Jefes de Portal Nv. 40 y recibir Ticket SR al ganar
    boss40 = client.post(
        "/api/v1/matchmaking/duel_monsters/gate/challenge",
        headers=h1,
        json={"legendary_duelist_id": "yami_yugi", "gate_level": 40},
    ).json()
    boss40_done = client.post(
        f"/api/v1/matchmaking/duel_monsters/rooms/{boss40['room_id']}/complete",
        headers=h1,
        json={"winner_user_id": id1},
    ).json()
    assert boss40_done["results"][id1]["gate_bonus"]["boss_lv40_ticket"] == "SR"