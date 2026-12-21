from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from card_tcg_ia.api.app import app


def _reg_trainer(client: TestClient) -> dict:
    s = uuid4().hex[:8]
    res = client.post(
        "/api/v1/auth/register",
        json={
            "alias": f"cynthia_{s}",
            "first_name": "Cynthia",
            "last_name": "Sinnoh",
            "nationality": "CO",
            "birth_date": "1995-08-15",
            "email": f"cynthia+{s}@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
            "preferred_tcgs": ["pokemon"],
            "terms_accepted": True,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_pokemon_match_evaluation_6_pods_emblems_and_titles() -> None:
    client = TestClient(app)
    auth = _reg_trainer(client)
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    # Partida perfecta: 6 premios tomados, 0 del rival, 2 Pokémon ex derrotados, 330 daño, 3 evoluciones -> >= 6000 pts (6 pods)
    eval_res = client.post(
        "/api/v1/progression/pokemon/match-evaluation",
        headers=headers,
        json={
            "outcome": "win",
            "match_format": "standard",
            "turns_taken": 4,
            "prizes_taken": 6,
            "opponent_prizes_taken": 0,
            "kos_scored": 3,
            "ex_pokemon_koed": 2,
            "evolutions_played": 3,
            "supporters_played": 2,
            "max_single_attack_damage": 330,
            "weakness_exploited": True,
        },
    )
    assert eval_res.status_code == 200
    body = eval_res.json()
    assert body["total_score"] >= 6000
    assert body["reward_pods_earned"] == 6
    assert len(body["rewards"]) == 6

    unlocked_ids = {e["emblem_id"] for e in body["newly_unlocked_emblems"]}
    assert {
        "first_pkm_win",
        "clean_sweep_prizes",
        "ex_hunter",
        "tera_heavy_hitter",
        "evolution_master",
    }.issubset(unlocked_ids)

    # Equipar título desbloqueado "Tera Striker" y verificar rechazo de uno aún bloqueado
    eq_ok = client.post(
        "/api/v1/progression/pokemon/titles/equip",
        headers=headers,
        json={"title": "Tera Striker"},
    )
    assert eq_ok.status_code == 200
    assert eq_ok.json()["equipped_title"] == "Tera Striker"

    eq_fail = client.post(
        "/api/v1/progression/pokemon/titles/equip",
        headers=headers,
        json={"title": "League Champion"},
    )
    assert eq_fail.status_code == 400

    # Sumar 4 victorias más (total racha = 5) para desbloquear "League Champion"
    for _ in range(4):
        r = client.post(
            "/api/v1/progression/pokemon/match-evaluation",
            headers=headers,
            json={"outcome": "win", "prizes_taken": 6, "opponent_prizes_taken": 2},
        )
        assert r.status_code == 200

    emblems_after = client.get("/api/v1/progression/pokemon/emblems", headers=headers).json()
    assert "League Champion" in emblems_after["unlocked_titles"]