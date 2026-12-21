from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from card_tcg_ia.api.app import app


def _register_user(client: TestClient) -> dict:
    suffix = uuid4().hex[:8]
    res = client.post(
        "/api/v1/auth/register",
        json={
            "alias": f"hub_player_{suffix}",
            "first_name": "Multi",
            "last_name": "Tcg",
            "nationality": "CO",
            "birth_date": "1996-05-10",
            "email": f"hub+{suffix}@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
            "preferred_tcgs": ["duel_monsters", "pokemon", "magic"],
            "terms_accepted": True,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_login_and_enter_all_three_tcg_worlds_with_unified_settlement() -> None:
    client = TestClient(app)
    auth = _register_user(client)
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    worlds_res = client.get("/api/v1/worlds", headers=headers)
    assert worlds_res.status_code == 200
    assert len(worlds_res.json()["worlds"]) == 3

    for tcg_id in ("pokemon", "magic", "duel_monsters"):
        entered = client.post(f"/api/v1/worlds/{tcg_id}/enter", headers=headers)
        assert entered.status_code == 200
        assert entered.json()["active_tcg"] == tcg_id

        settled = client.post(
            f"/api/v1/worlds/{tcg_id}/matches/settle",
            headers=headers,
            json={
                "room_id": f"room-{tcg_id}-1",
                "winner_user_id": auth["user"]["user_id"],
                "outcome_for_actor": "win",
                "opponent_user_id": "ai_boss",
            },
        )
        assert settled.status_code == 200
        assert settled.json()["social_history_recorded"] is True