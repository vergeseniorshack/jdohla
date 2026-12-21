from __future__ import annotations

import json
from fastapi.testclient import TestClient

from card_tcg_ia.api import app as app_module
from card_tcg_ia.api.app import _ACTIVE_SESSIONS, SESSION_STORE, app

client = TestClient(app)


def test_duel_rehydrates_after_in_memory_cache_clear_and_continues_stepping() -> None:
    # 1. Crear duelo de Duel Monsters y avanzar un paso
    create_resp = client.post("/api/v1/duels", json={"tcg_id": "duel_monsters"})
    assert create_resp.status_code == 200
    game_id = create_resp.json()["game_id"]

    step_1 = client.post(f"/api/v1/duels/{game_id}/step")
    assert step_1.status_code == 200
    narration_before_restart = step_1.json()["narration"]
    assert len(narration_before_restart) >= 1

    # 2. Simular reinicio del proceso FastAPI vaciando _ACTIVE_SESSIONS
    _ACTIVE_SESSIONS.clear()
    assert game_id not in _ACTIVE_SESSIONS

    # 3. Consultar estado, avanzar otro turno y pedir consejo IA sobre la sesión rehidratada
    restored_get = client.get(f"/api/v1/duels/{game_id}")
    assert restored_get.status_code == 200
    assert restored_get.json()["game_id"] == game_id
    assert len(restored_get.json()["narration"]) >= len(narration_before_restart)
    assert game_id in _ACTIVE_SESSIONS

    step_2 = client.post(f"/api/v1/duels/{game_id}/step")
    assert step_2.status_code == 200

    ai_resp = client.post(
        f"/api/v1/duels/{game_id}/ai/assist",
        json={"mode": "tactical_hint", "provider_override": "heuristic_local"},
    )
    assert ai_resp.status_code == 200
    assert ai_resp.json()["game_id"] == game_id


def test_list_recent_duels_endpoint_includes_created_session() -> None:
    create_resp = client.post("/api/v1/duels", json={"tcg_id": "pokemon"})
    assert create_resp.status_code == 200
    game_id = create_resp.json()["game_id"]

    list_resp = client.get("/api/v1/duels", params={"limit": 15, "tcg_id": "pokemon"})
    assert list_resp.status_code == 200
    payload = list_resp.json()
    assert payload["count"] >= 1
    assert any(item["game_id"] == game_id for item in payload["duels"])


def test_live_postgres_and_redis_persistence_when_infrastructure_is_connected() -> None:
    """
    Si PostgreSQL y Redis están en línea (por ejemplo dentro de Docker Compose),
    verifica que la fila exista realmente en `duel_sessions` y la llave en Redis,
    y que si borramos Redis también se recupere desde PostgreSQL.
    """
    infra = app_module._check_infrastructure()
    create_resp = client.post("/api/v1/duels", json={"tcg_id": "magic"})
    assert create_resp.status_code == 200
    game_id = create_resp.json()["game_id"]

    r_client = SESSION_STORE._redis_client()
    if infra["redis"] == "connected" and r_client is not None:
        raw_redis = r_client.get(f"tcg:duel:session:{game_id}")
        assert raw_redis is not None
        assert json.loads(raw_redis)["game_id"] == game_id
        # Borrar de Redis y de RAM para forzar recuperación real desde PostgreSQL
        r_client.delete(f"tcg:duel:session:{game_id}")

    if infra["postgres"] == "connected":
        _ACTIVE_SESSIONS.pop(game_id, None)
        SESSION_STORE._ram_snapshots.pop(game_id, None)

        from_pg = SESSION_STORE.load_duel_envelope(game_id)
        assert from_pg is not None
        assert from_pg["game_id"] == game_id
        assert from_pg["tcg_id"] == "magic"