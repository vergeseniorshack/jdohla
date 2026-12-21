# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from card_tcg_ia.api.app import app


def _reg_duelist(client: TestClient) -> dict:
    s = uuid4().hex[:8]
    res = client.post(
        "/api/v1/auth/register",
        json={
            "alias": f"kaiba_corp_{s}",
            "first_name": "Seto",
            "last_name": "Kaiba",
            "nationality": "CO",
            "birth_date": "1995-10-25",
            "email": f"kaiba+{s}@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
            "preferred_tcgs": ["duel_monsters"],
            "terms_accepted": True,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_ygo_duel_assessment_8_chests_trophies_and_equippable_titles() -> None:
    client = TestClient(app)
    auth = _reg_duelist(client)
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    # Duelo épico: Victoria rápida, sin daño, remontada, >9999 daño, tributo + prismáticas -> >= 8000 puntos (8 cofres)
    assess = client.post(
        "/api/v1/progression/duel_monsters/duel-assessment",
        headers=headers,
        json={
            "outcome": "win",
            "turns_taken": 3,
            "lp_remaining": 4000,
            "starting_lp": 4000,
            "comeback_victory": True,
            "max_single_damage": 10500,
            "deck_out_win": False,
            "cards_played": 6,
            "spells_activated": 2,
            "traps_activated": 1,
            "special_summons": 2,
            "tribute_summons": 1,
            "prismatic_cards_played": 5,
        },
    )
    assert assess.status_code == 200
    body = assess.json()
    assert body["total_score"] >= 8000
    assert body["chests_earned"] == 8
    assert len(body["rewards"]) == 8

    unlocked_ids = {t["trophy_id"] for t in body["newly_unlocked_trophies"]}
    assert {
        "first_ygo_win",
        "heart_of_the_cards",
        "blue_eyes_crusher",
        "over_9999_damage",
        "untouchable_duelist",
    }.issubset(unlocked_ids)

    # Verificar que el título "Heart of the Cards" se puede equipar y uno no desbloqueado da 400
    trophies_view = client.get("/api/v1/progression/duel_monsters/trophies", headers=headers)
    assert trophies_view.status_code == 200
    assert "Heart of the Cards" in trophies_view.json()["unlocked_titles"]

    eq_ok = client.post(
        "/api/v1/progression/duel_monsters/titles/equip",
        headers=headers,
        json={"title": "Heart of the Cards"},
    )
    assert eq_ok.status_code == 200
    assert eq_ok.json()["equipped_title"] == "Heart of the Cards"

    eq_fail = client.post(
        "/api/v1/progression/duel_monsters/titles/equip",
        headers=headers,
        json={"title": "Unstoppable Pharaoh"},
    )
    assert eq_fail.status_code == 400

    # Alcanzar racha de 5 victorias (ya lleva 1, sumamos 4 más) para desbloquear "streak_5_wins"
    for _ in range(4):
        r = client.post(
            "/api/v1/progression/duel_monsters/duel-assessment",
            headers=headers,
            json={"outcome": "win", "turns_taken": 5, "max_single_damage": 2000},
        )
        assert r.status_code == 200

    after_streak = client.get("/api/v1/progression/duel_monsters/trophies", headers=headers).json()
    assert "Unstoppable Pharaoh" in after_streak["unlocked_titles"]