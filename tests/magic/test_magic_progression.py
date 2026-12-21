# free signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from card_tcg_ia.api.app import app


def _reg_planeswalker(client: TestClient) -> dict:
    s = uuid4().hex[:8]
    res = client.post(
        "/api/v1/auth/register",
        json={
            "alias": f"jace_vryn_{s}",
            "first_name": "Jace",
            "last_name": "Beleren",
            "nationality": "CO",
            "birth_date": "1994-07-18",
            "email": f"jace+{s}@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
            "preferred_tcgs": ["magic"],
            "terms_accepted": True,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_magic_spark_leveling_mastery_pass_quest_reroll_and_feature_unlocks() -> None:
    client = TestClient(app)
    auth = _reg_planeswalker(client)
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    # 1. Estado inicial Nivel 1: Ranked Constructed (Nv. 4) y Liliana (Nv. 3) están bloqueados
    sanctum = client.get("/api/v1/progression/magic/sanctum", headers=headers)
    assert sanctum.status_code == 200
    body = sanctum.json()
    assert body["spark_level"] == 1
    assert body["wallet"]["gold"] == 2500
    assert body["wallet"]["wildcards"]["R"] == 2

    assert (
        client.get(
            "/api/v1/progression/magic/features/ranked_constructed", headers=headers
        ).json()["unlocked"]
        is False
    )
    assert (
        client.post(
            "/api/v1/progression/magic/avatars/select",
            headers=headers,
            json={"avatar_id": "liliana_vess"},
        ).status_code
        == 403
    )

    # 2. Desbloquear Set Mastery Pass con Gemas (+1 Draft Token inmediato) y hacer Reroll de misión de 500 -> 750 Oro
    mp = client.post("/api/v1/progression/magic/set-mastery/unlock", headers=headers)
    assert mp.status_code == 200
    assert mp.json()["set_mastery"]["is_mastery_pass_unlocked"] is True
    assert mp.json()["wallet"]["draft_tokens"] == 1

    reroll = client.post(
        "/api/v1/progression/magic/quests/mtg-q-lands/reroll", headers=headers
    )
    assert reroll.status_code == 200
    assert reroll.json()["rerolls_available"] == 0
    upgraded_q = next(q for q in reroll.json()["quests"] if q["quest_id"] == "mtg-q-lands")
    assert upgraded_q["reward_gold"] == 750

    # 3. Jugar 2 victorias lanzando hechizos y atacando -> sube Spark Level >= 4, sube Set Mastery y completa misiones
    for _ in range(2):
        prog = client.post(
            "/api/v1/progression/magic/match-progress",
            headers=headers,
            json={"outcome": "win", "spells_cast": 8, "lands_played": 6, "creatures_attacked": 8},
        )
        assert prog.status_code == 200

    # Reclamar misión mejorada de 750 de Oro
    claim = client.post(
        "/api/v1/progression/magic/quests/mtg-q-lands/claim", headers=headers
    )
    assert claim.status_code == 200
    assert claim.json()["gold_awarded"] == 750

    # Ahora Liliana (Nv. 3) y Ranked Constructed (Nv. 4) están habilitados
    assert (
        client.post(
            "/api/v1/progression/magic/avatars/select",
            headers=headers,
            json={"avatar_id": "liliana_vess"},
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/api/v1/progression/magic/features/ranked_constructed", headers=headers
        ).json()["unlocked"]
        is True
    )