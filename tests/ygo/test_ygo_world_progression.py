# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from card_tcg_ia.api.app import app


def _register_ygo_player(client: TestClient) -> dict:
    s = uuid4().hex[:8]
    res = client.post(
        "/api/v1/auth/register",
        json={
            "alias": f"ygo_duelist_{s}",
            "first_name": "Yugi",
            "last_name": "Muto",
            "nationality": "CO",
            "birth_date": "1996-06-04",
            "email": f"yugi+{s}@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
            "preferred_tcgs": ["duel_monsters"],
            "terms_accepted": True,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_ygo_world_stages_character_leveling_skills_and_feature_unlocks() -> None:
    client = TestClient(app)
    auth = _register_ygo_player(client)
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    # 1. Estado inicial Fase 1: Ranked bloqueado (requiere Fase 4), Joey bloqueado (Fase 3)
    world = client.get("/api/v1/progression/duel_monsters/world", headers=headers)
    assert world.status_code == 200
    body = world.json()
    assert body["stage"] == 1
    assert body["active_character_id"] == "yami_yugi"
    assert body["wallet"]["gems"] == 500

    ranked_check = client.get(
        "/api/v1/progression/duel_monsters/features/ranked_pvp", headers=headers
    )
    assert ranked_check.status_code == 200
    assert ranked_check.json()["unlocked"] is False

    locked_joey = client.post(
        "/api/v1/progression/duel_monsters/characters/select",
        headers=headers,
        json={"character_id": "joey_wheeler"},
    )
    assert locked_joey.status_code == 403

    # Cambiar a Seto Kaiba (desbloqueado en Fase 1)
    sel_kaiba = client.post(
        "/api/v1/progression/duel_monsters/characters/select",
        headers=headers,
        json={"character_id": "seto_kaiba"},
    )
    assert sel_kaiba.status_code == 200
    assert sel_kaiba.json()["active_character_id"] == "seto_kaiba"

    # 2. Jugar 2 duelos ganados en Fase 1 -> sube niveles de Kaiba, desbloquea Holy Guard (Nv 4) y completa Fase 1
    for _ in range(2):
        prog = client.post(
            "/api/v1/progression/duel_monsters/duel-progress",
            headers=headers,
            json={"outcome": "win", "cards_played": 5},
        )
        assert prog.status_code == 200

    # Equipar la nueva habilidad Holy Guard ganada al subir de nivel
    eq = client.post(
        "/api/v1/progression/duel_monsters/characters/equip-skill",
        headers=headers,
        json={"character_id": "seto_kaiba", "skill_name": "Holy Guard"},
    )
    assert eq.status_code == 200

    # 3. Avanzar de Fase 1 -> Fase 2 -> Fase 3 -> Fase 4 para desbloquear a Joey y Ranked PvP
    adv_1_to_2 = client.post("/api/v1/progression/duel_monsters/stage/advance", headers=headers)
    assert adv_1_to_2.status_code == 200
    assert adv_1_to_2.json()["new_stage"] == 2

    # Completar Fase 2 (3 duelos, 2 victorias, 7 cartas) y subir a Fase 3 (desbloquea Joey + Portal Nv. 30)
    for _ in range(3):
        client.post(
            "/api/v1/progression/duel_monsters/duel-progress",
            headers=headers,
            json={"outcome": "win", "cards_played": 4},
        )
    adv_2_to_3 = client.post("/api/v1/progression/duel_monsters/stage/advance", headers=headers)
    assert adv_2_to_3.status_code == 200
    assert "Joey Wheeler" in adv_2_to_3.json()["newly_unlocked_characters"]

    # Ahora Joey sí se puede seleccionar
    assert (
        client.post(
            "/api/v1/progression/duel_monsters/characters/select",
            headers=headers,
            json={"character_id": "joey_wheeler"},
        ).status_code
        == 200
    )

    # Completar Fase 3 y avanzar a Fase 4 -> Ranked PvP queda desbloqueado
    for _ in range(4):
        client.post(
            "/api/v1/progression/duel_monsters/duel-progress",
            headers=headers,
            json={"outcome": "win", "cards_played": 5},
        )
    adv_3_to_4 = client.post("/api/v1/progression/duel_monsters/stage/advance", headers=headers)
    assert adv_3_to_4.status_code == 200
    assert adv_3_to_4.json()["new_stage"] == 4

    ranked_after = client.get(
        "/api/v1/progression/duel_monsters/features/ranked_pvp", headers=headers
    )
    assert ranked_after.json()["unlocked"] is True

    # Verificar que la campana social recibió las notificaciones de ascenso de Fase y Habilidades
    notifs = client.get("/api/v1/notifications", headers=headers).json()
    assert notifs["unread_count"] >= 3