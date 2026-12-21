from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from card_tcg_ia.api.app import app


def _reg(client: TestClient, alias: str, email: str) -> dict:
    s = uuid4().hex[:8]
    lp, dp = email.split("@", 1)
    res = client.post(
        "/api/v1/auth/register",
        json={
            "alias": f"{alias}_{s}",
            "first_name": "Test",
            "last_name": "User",
            "nationality": "CO",
            "birth_date": "1995-01-01",
            "email": f"{lp}+{s}@{dp}",
            "password": "Password123!",
            "confirm_password": "Password123!",
            "preferred_tcgs": ["duel_monsters", "pokemon", "magic"],
            "terms_accepted": True,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_friends_presence_blocks_matches_binder_search_and_notif_prefs() -> None:
    client = TestClient(app)
    u1 = _reg(client, "p1", "p1@example.com")
    u2 = _reg(client, "p2", "p2@example.com")
    h1 = {"Authorization": f"Bearer {u1['access_token']}"}
    h2 = {"Authorization": f"Bearer {u2['access_token']}"}
    id1 = u1["user"]["user_id"]
    id2 = u2["user"]["user_id"]

    # 1. Amistad + presencia
    inv = client.post("/api/v1/social/friends/requests", headers=h1, json={"target_user_id": id2}).json()
    assert client.post(f"/api/v1/social/friends/requests/{inv['invite_id']}/respond", headers=h2, json={"accept": True}).status_code == 200
    assert client.patch("/api/v1/social/presence", headers=h1, json={"presence": "in_duel", "activity_note": "Duelo ranked"}).status_code == 200
    friends = client.get("/api/v1/social/friends", headers=h2).json()
    assert any(f["user_id"] == id1 and f["presence"] == "in_duel" for f in friends)

    # 2. Historial de duelos y enfrentamientos directos
    m_res = client.post(
        "/api/v1/social/matches",
        headers=h1,
        json={"opponent_user_id": id2, "tcg_id": "pokemon", "outcome": "win", "duration_seconds": 420},
    )
    assert m_res.status_code == 200
    assert len(client.get(f"/api/v1/social/matches?opponent_user_id={id2}", headers=h1).json()) >= 1

    # 3. Vitrina y wishlist solo visibles para amigos
    assert client.post(
        "/api/v1/social/binder-wishlist",
        headers=h1,
        json={"kind": "trade_binder", "card_id": "dm-blue-eyes", "card_name": "Blue-Eyes White Dragon", "tcg_id": "duel_monsters"},
    ).status_code == 200
    binder = client.get(f"/api/v1/social/binder-wishlist/{id1}", headers=h2).json()
    assert len(binder) >= 1

    # 4. Buscador universal con filtros tcg_id y sort_by
    s_res = client.get("/api/v1/search?q=&scope=cards&tcg_id=magic&sort_by=title", headers=h1)
    assert s_res.status_code == 200
    assert all(item["tcg_id"] == "magic" for item in s_res.json()["results"])

    # 5. Preferencias de notificación y limpieza de leídas
    assert client.put(
        "/api/v1/notifications/preferences",
        headers=h2,
        json={"muted_kinds": ["chat_message"], "notify_on_friend_online": False},
    ).status_code == 200
    assert client.post("/api/v1/notifications/read-all", headers=h2).status_code == 200
    assert client.post("/api/v1/notifications/clear-read", headers=h2).status_code == 200

    # 6. Bloqueo revoca amistad y chat
    assert client.post(f"/api/v1/social/blocks/{id2}", headers=h1).status_code == 200
    assert client.post("/api/v1/social/chat/messages", headers=h1, json={"recipient_user_id": id2, "content": "test"}).status_code == 403