# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from card_tcg_ia.api.app import app


def _register_trainer(client: TestClient) -> dict:
    s = uuid4().hex[:8]
    res = client.post(
        "/api/v1/auth/register",
        json={
            "alias": f"ash_ketchum_{s}",
            "first_name": "Ash",
            "last_name": "Ketchum",
            "nationality": "CO",
            "birth_date": "1997-04-01",
            "email": f"ash+{s}@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
            "preferred_tcgs": ["pokemon"],
            "terms_accepted": True,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_pokemon_trainer_leveling_battle_pass_quests_partners_and_unlocks() -> None:
    client = TestClient(app)
    auth = _register_trainer(client)
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    # 1. Estado inicial Nivel 1: Ranked bloqueado (requiere Nv. 4) y Charizard bloqueado (Nv. 3)
    hub = client.get("/api/v1/progression/pokemon/hub", headers=headers)
    assert hub.status_code == 200
    body = hub.json()
    assert body["trainer_level"] == 1
    assert body["active_partner_id"] == "pikachu"
    assert body["wallet"]["crystals"] == 600

    assert (
        client.get("/api/v1/progression/pokemon/features/ranked_ladder", headers=headers).json()[
            "unlocked"
        ]
        is False
    )
    assert (
        client.post(
            "/api/v1/progression/pokemon/partners/select",
            headers=headers,
            json={"partner_id": "charizard"},
        ).status_code
        == 403
    )

    # 2. Activar Pase de Batalla Premium con los 600 Cristales iniciales
    prem = client.post("/api/v1/progression/pokemon/battle-pass/upgrade", headers=headers)
    assert prem.status_code == 200
    assert prem.json()["battle_pass"]["is_premium"] is True

    # 3. Registrar 2 victorias tomando 6 premios cada una -> sube a Nivel 5, sube Tiers del Pase y completa misiones
    for _ in range(2):
        res = client.post(
            "/api/v1/progression/pokemon/match-progress",
            headers=headers,
            json={"outcome": "win", "prizes_taken": 6, "evolutions_played": 3, "kos_scored": 4},
        )
        assert res.status_code == 200

    hub_after = client.get("/api/v1/progression/pokemon/hub", headers=headers).json()
    assert hub_after["trainer_level"] >= 5
    assert hub_after["battle_pass"]["tier"] >= 3

    # Ahora Charizard (Nv. 3) y Ranked Ladder (Nv. 4) están desbloqueados; Mewtwo (Nv. 6) sigue bloqueado
    assert (
        client.post(
            "/api/v1/progression/pokemon/partners/select",
            headers=headers,
            json={"partner_id": "charizard"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/progression/pokemon/partners/select",
            headers=headers,
            json={"partner_id": "mewtwo"},
        ).status_code
        == 403
    )
    assert (
        client.get("/api/v1/progression/pokemon/features/ranked_ladder", headers=headers).json()[
            "unlocked"
        ]
        is True
    )

    # 4. Reclamar recompensa de la misión "Gana 1 partida"
    claim = client.post(
        "/api/v1/progression/pokemon/quests/pkm-q-win-1/claim", headers=headers
    )
    assert claim.status_code == 200
    assert claim.json()["crystals_awarded"] == 100

    # Verificar que la campana social recibió la notificación de subida de nivel
    notifs = client.get("/api/v1/notifications", headers=headers).json()
    assert notifs["unread_count"] >= 1