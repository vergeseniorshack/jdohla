# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from fastapi.testclient import TestClient

from card_tcg_ia.api.app import app


def test_narrative_level_0_isolation_gate_tomes_and_character_unlock_flow() -> None:
    client = TestClient(app)
    headers = {"X-User-Id": "duelist-narrative-e2e-1"}

    # 1. Inicia en Nivel 0 en Duel Monsters con Aoi Kazama como guía
    p0 = client.get("/api/v1/narrative/duel_monsters/progress", headers=headers)
    assert p0.status_code == 200
    body0 = p0.json()
    assert body0["current_level"] == 0
    assert body0["active_companion_character_id"] == "dm_aoi_kazama"
    assert body0["tomes_display_name"] == "Códices del Milenio"

    # 2. Otorgar suficiente XP para subir de Nivel 0 -> 4 y quedar frenado en el Gate de Nivel 4 -> 5
    # XP requerida: L0(250) + L1(700) + L2(1350) + L3(2200) + L4(3250) = 7750 XP
    xp_res = client.post(
        "/api/v1/narrative/duel_monsters/xp",
        json={"xp_amount": 8500, "tomes_amount": 0},
        headers=headers,
    )
    assert xp_res.status_code == 200
    gated = xp_res.json()["progress"]
    assert gated["current_level"] == 4
    assert gated["progress_percent"] == 100.0
    assert gated["status"] == "XP_CAPPED_GATE_LOCKED"
    assert "dm_m_ch1_boss" in gated["pending_gate_missions"]

    # Magic sigue intacto en Nivel 0 (aislamiento total entre mundos TCG)
    mtg_p0 = client.get("/api/v1/narrative/magic/progress", headers=headers)
    assert mtg_p0.status_code == 200
    assert mtg_p0.json()["current_level"] == 0

    # Intentar subir a Nivel 5 sin vencer al jefe ni tener el Tomo devuelve 409
    blocked_up = client.post("/api/v1/narrative/duel_monsters/level-up", headers=headers)
    assert blocked_up.status_code == 409

    # 3. Completar y reclamar la misión de Jefe del Acto I (entrega 1 Códice + título cosmético)
    ev = client.post(
        "/api/v1/narrative/duel_monsters/missions/events",
        json={"event_key": "boss_defeated:dm_renji_kuroda", "increment": 1},
        headers=headers,
    )
    assert ev.status_code == 200

    claim = client.post(
        "/api/v1/narrative/duel_monsters/missions/dm_m_ch1_boss/claim",
        headers=headers,
    )
    assert claim.status_code == 200
    assert claim.json()["tomes_granted"] == 1
    assert claim.json()["progress"]["status"] == "READY_FOR_RANK_UP"

    # 4. Ejecutar el ascenso a Nivel 5 consumiendo 1 Tomo y desbloqueando a Renji Kuroda
    lvl_up = client.post("/api/v1/narrative/duel_monsters/level-up", headers=headers)
    assert lvl_up.status_code == 200
    up_data = lvl_up.json()
    assert up_data["new_level"] == 5
    assert up_data["tomes_consumed"] == 1
    assert "dm_renji_kuroda" in up_data["newly_unlocked_characters"]

    # 5. Equipar el título ganado en el Avatar e interactuar con Renji recién desbloqueado
    av_patch = client.patch(
        "/api/v1/narrative/duel_monsters/avatar",
        json={"title_badge_id": "ttl_dm_street_breaker", "outfit_id": "out_dm_street_coat"},
        headers=headers,
    )
    assert av_patch.status_code == 200
    assert av_patch.json()["avatar"]["title_badge_id"] == "ttl_dm_street_breaker"

    interact = client.post(
        "/api/v1/narrative/duel_monsters/characters/dm_renji_kuroda/interact",
        json={"trigger_type": "mirror_or_rival_intro", "rival_character_id": "dm_valeria_vance"},
        headers=headers,
    )
    assert interact.status_code == 200
    assert "Valeria" in interact.json()["dialogue"]["text"]