# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from card_tcg_ia.api.app import app


def _reg_mage(client: TestClient) -> dict:
    s = uuid4().hex[:8]
    res = client.post(
        "/api/v1/auth/register",
        json={
            "alias": f"teferi_mage_{s}",
            "first_name": "Teferi",
            "last_name": "Akosa",
            "nationality": "CO",
            "birth_date": "1992-11-03",
            "email": f"teferi+{s}@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
            "preferred_tcgs": ["magic"],
            "terms_accepted": True,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_magic_daily_win_wheel_icr_drops_achievements_and_titles() -> None:
    client = TestClient(app)
    auth = _reg_mage(client)
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    # 1. Primera victoria del día: Control sin criaturas + Mill + Ultimate de Planeswalker + 6 hechizos en 1 turno
    # Debe otorgar +250 Oro de la 1ª victoria diaria, +275 Mastery XP (25 diario + 250 semanal) y grado Mythic
    ev1 = client.post(
        "/api/v1/progression/magic/match-evaluation",
        headers=headers,
        json={
            "outcome": "win",
            "turns_taken": 8,
            "life_remaining": 52,
            "spells_cast": 10,
            "max_spells_single_turn": 6,
            "lands_played": 7,
            "creatures_attacked": 0,
            "creature_spells_cast": 0,
            "planeswalker_ultimates_used": 1,
            "mill_victory": True,
            "poison_victory": False,
            "max_noncombat_damage_turn": 0,
        },
    )
    assert ev1.status_code == 200
    b1 = ev1.json()
    assert b1["planeswalker_grade"] == "Mythic"
    assert b1["win_wheel_reward"]["daily_win_number"] == 1
    assert b1["win_wheel_reward"]["gold_awarded"] == 250
    assert b1["win_wheel_reward"]["mastery_xp_awarded"] == 275

    unlocked_ids = {a["achievement_id"] for a in b1["newly_unlocked_achievements"]}
    assert {
        "spark_ignited",
        "mill_icious",
        "arcane_assault",
        "going_ultimate",
        "test_of_endurance",
        "a_party_of_none",
    }.issubset(unlocked_ids)

    # 2. Equipar título "Mind Sculptor" ganado por Mill-icious
    eq = client.post(
        "/api/v1/progression/magic/titles/equip",
        headers=headers,
        json={"title": "Mind Sculptor"},
    )
    assert eq.status_code == 200
    assert eq.json()["equipped_title"] == "Mind Sculptor"

    # Título aún bloqueado ("Phyrexian Compleat") devuelve 400
    assert (
        client.post(
            "/api/v1/progression/magic/titles/equip",
            headers=headers,
            json={"title": "Phyrexian Compleat"},
        ).status_code
        == 400
    )

    # 3. Completar victorias 2, 3, 4 y llegar a la 5ª victoria diaria -> entrega ICR (Individual Card Reward)
    last_wheel = None
    for _ in range(4):
        r = client.post(
            "/api/v1/progression/magic/match-evaluation",
            headers=headers,
            json={"outcome": "win", "poison_victory": True},
        )
        assert r.status_code == 200
        last_wheel = r.json()["win_wheel_reward"]

    assert last_wheel is not None
    assert last_wheel["daily_win_number"] == 5
    assert last_wheel["icr_card_id"] is not None