# free signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from card_tcg_ia.api.app import app

client = TestClient(app)


@pytest.mark.parametrize("tcg_id", ["duel_monsters", "pokemon", "magic"])
def test_replay_timeline_branching_and_what_if_comparison(tcg_id: str) -> None:
    # 1) Crear duelo y avanzar dos pasos
    create_resp = client.post("/api/v1/duels", json={"tcg_id": tcg_id})
    assert create_resp.status_code == 200
    game_id = create_resp.json()["game_id"]

    step1 = client.post(f"/api/v1/duels/{game_id}/step")
    assert step1.status_code == 200
    step2 = client.post(f"/api/v1/duels/{game_id}/step")
    assert step2.status_code == 200

    # 2) Verificar timeline con 3 snapshots (step_index 0, 1 y 2)
    timeline_resp = client.get(f"/api/v1/duels/{game_id}/replay")
    assert timeline_resp.status_code == 200
    timeline_data = timeline_resp.json()
    assert timeline_data["total_steps"] == 3
    assert [item["step_index"] for item in timeline_data["timeline"]] == [0, 1, 2]

    # 3) Inspeccionar snapshot intermedio (step_index = 1)
    snap1_resp = client.get(f"/api/v1/duels/{game_id}/replay/steps/1")
    assert snap1_resp.status_code == 200
    snap1_turn = snap1_resp.json()["turn_number"]

    # 4) Rebobinar al step_index = 1 y crear rama What-If
    branch_resp = client.post(
        f"/api/v1/duels/{game_id}/replay/branch",
        json={
            "step_index": 1,
            "label": f"Test What-If {tcg_id}",
            "created_by": "duelist_tester",
        },
    )
    assert branch_resp.status_code == 200
    branch_payload = branch_resp.json()
    branch_game_id = branch_payload["branch"]["branch_game_id"]
    assert f"{tcg_id}-whatif-" in branch_game_id
    assert branch_payload["duel"]["turn"] == snap1_turn

    # 5) Avanzar la rama What-If sin alterar el timeline de la partida original
    branch_step = client.post(f"/api/v1/duels/{branch_game_id}/step")
    assert branch_step.status_code == 200

    orig_after = client.get(f"/api/v1/duels/{game_id}/replay")
    assert orig_after.json()["total_steps"] == 3
    assert any(b["branch_game_id"] == branch_game_id for b in orig_after.json()["branches"])

    # 6) Comparar línea original vs rama What-If
    cmp_resp = client.post(
        f"/api/v1/duels/{game_id}/replay/compare",
        json={"branch_game_id": branch_game_id},
    )
    assert cmp_resp.status_code == 200
    cmp_data = cmp_resp.json()
    assert cmp_data["tcg_id"] == tcg_id
    assert cmp_data["verdict"] in {"what_if_better", "original_better", "even"}
    assert "advantage_delta" in cmp_data
    assert cmp_data["copilot_context"] is not None