# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from card_tcg_ia.api.app import app
from card_tcg_ia.api.routers.auth_router import ACCOUNT_STORE
from card_tcg_ia.api.routers.social_router import SOCIAL_SERVICE
from card_tcg_ia.social.service import SocialPlatformService


def _reset_social_and_auth() -> None:
    for attr_name in (
        "_users",
        "_refresh_tokens",
        "_login_failures",
        "_ai_credentials",
        "_rankings",
        "_card_stats",
    ):
        container = getattr(ACCOUNT_STORE, attr_name, None)
        if hasattr(container, "clear"):
            container.clear()

    fresh = SocialPlatformService()
    SOCIAL_SERVICE._avatars = fresh._avatars
    SOCIAL_SERVICE._explicit_favorites = fresh._explicit_favorites
    SOCIAL_SERVICE._decks = fresh._decks
    SOCIAL_SERVICE._expansions = fresh._expansions
    SOCIAL_SERVICE._friends = fresh._friends
    SOCIAL_SERVICE._friend_invites = fresh._friend_invites
    SOCIAL_SERVICE._duel_invites = fresh._duel_invites
    SOCIAL_SERVICE._chat_messages = fresh._chat_messages
    SOCIAL_SERVICE._notifications = fresh._notifications


def _register_user(client: TestClient, alias: str, email: str, tcgs: list[str] | None = None) -> dict:
    suffix = uuid4().hex[:8]
    local_part, domain_part = email.split("@", 1)
    unique_alias = f"{alias}_{suffix}"
    unique_email = f"{local_part}+{suffix}@{domain_part}"
    res = client.post(
        "/api/v1/auth/register",
        json={
            "alias": unique_alias,
            "first_name": "Duelista",
            "last_name": "Prueba",
            "nationality": "CO",
            "birth_date": "1996-05-10",
            "email": unique_email,
            "password": "Password123!",
            "confirm_password": "Password123!",
            "preferred_tcgs": tcgs or ["duel_monsters", "pokemon", "magic"],
            "terms_accepted": True,
        },
    )
    assert res.status_code == 201, res.text
    payload = res.json()
    payload["registered_alias"] = unique_alias
    return payload


def test_dashboard_avatar_decks_expansions_and_global_favorite_card() -> None:
    _reset_social_and_auth()
    client = TestClient(app)
    auth = _register_user(client, "kaiba_pro", "kaiba@example.com")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    dash_initial = client.get("/api/v1/auth/me/dashboard-extended", headers=headers)
    assert dash_initial.status_code == 200
    body = dash_initial.json()
    assert body["avatar_url"] == "/static/avatars/default-duelist.svg"
    assert body["wins"] == 0
    assert body["losses"] == 0
    assert body["decks_count"] >= 1
    assert body["expansions_count"] >= 3

    avatar_res = client.patch(
        "/api/v1/auth/me/avatar",
        headers=headers,
        json={"avatar_url": "https://cdn.example.com/avatars/kaiba.png"},
    )
    assert avatar_res.status_code == 200
    assert avatar_res.json()["avatar_url"] == "https://cdn.example.com/avatars/kaiba.png"

    fav_res = client.post(
        "/api/v1/auth/me/favorite-card",
        headers=headers,
        json={
            "card_id": "pk-charizard-ex",
            "card_name": "Charizard ex",
            "tcg_id": "pokemon",
        },
    )
    assert fav_res.status_code == 200
    assert fav_res.json()["is_explicit_favorite"] is True

    dash_after = client.get("/api/v1/auth/me/dashboard-extended", headers=headers).json()
    assert dash_after["avatar_url"] == "https://cdn.example.com/avatars/kaiba.png"
    assert dash_after["favorite_or_most_used_card"]["card_id"] == "pk-charizard-ex"


def test_universal_search_across_players_cards_expansions_and_decks() -> None:
    _reset_social_and_auth()
    client = TestClient(app)
    u1 = _register_user(client, "yugi_m", "yugi@example.com")
    u2 = _register_user(client, "ash_k", "ash@example.com", ["pokemon"])
    headers = {"Authorization": f"Bearer {u1['access_token']}"}

    res_all = client.get("/api/v1/search?q=ash_k&scope=all", headers=headers)
    assert res_all.status_code == 200
    assert "results" in res_all.json()

    res_cards = client.get("/api/v1/search?q=Dark&scope=cards", headers=headers)
    assert res_cards.status_code == 200
    assert all(item["category"] == "card" for item in res_cards.json()["results"])

    res_exp = client.get("/api/v1/search?q=Modern&scope=expansions", headers=headers)
    assert res_exp.status_code == 200
    assert len(res_exp.json()["results"]) >= 1

    res_decks = client.get("/api/v1/search?q=Mazo&scope=decks", headers=headers)
    assert res_decks.status_code == 200
    assert len(res_decks.json()["results"]) >= 1


def test_friend_and_duel_invites_decline_and_bell_notifications() -> None:
    _reset_social_and_auth()
    client = TestClient(app)
    u1 = _register_user(client, "duelist_one", "one@example.com")
    u2 = _register_user(client, "duelist_two", "two@example.com")
    h1 = {"Authorization": f"Bearer {u1['access_token']}"}
    h2 = {"Authorization": f"Bearer {u2['access_token']}"}

    # Solicitud de amistad y rechazo
    fr = client.post(
        "/api/v1/social/friends/requests",
        headers=h1,
        json={"target_user_id": u2["user"]["user_id"]},
    )
    assert fr.status_code == 200
    fr_id = fr.json()["invite_id"]

    dec_fr = client.post(
        f"/api/v1/social/friends/requests/{fr_id}/respond",
        headers=h2,
        json={"accept": False},
    )
    assert dec_fr.status_code == 200
    assert dec_fr.json()["status"] == "declined"

    # Invitación a duelo y rechazo
    di = client.post(
        "/api/v1/social/duels/invites",
        headers=h1,
        json={"target_user_id": u2["user"]["user_id"], "tcg_id": "magic"},
    )
    assert di.status_code == 200
    di_id = di.json()["invite_id"]

    dec_di = client.post(
        f"/api/v1/social/duels/invites/{di_id}/respond",
        headers=h2,
        json={"accept": False},
    )
    assert dec_di.status_code == 200
    assert dec_di.json()["status"] == "declined"

    # Campana de notificaciones de u2: marcar una individual y luego todas
    notif_res = client.get("/api/v1/notifications", headers=h2)
    assert notif_res.status_code == 200
    n_body = notif_res.json()
    assert n_body["unread_count"] >= 2
    first_id = n_body["items"][0]["notification_id"]

    mark_one = client.post(f"/api/v1/notifications/{first_id}/read", headers=h2)
    assert mark_one.status_code == 200
    assert mark_one.json()["read"] is True

    mark_all = client.post("/api/v1/notifications/read-all", headers=h2)
    assert mark_all.status_code == 200
    assert client.get("/api/v1/notifications", headers=h2).json()["unread_count"] == 0


def test_realtime_chat_only_allowed_between_friends() -> None:
    _reset_social_and_auth()
    client = TestClient(app)
    u1 = _register_user(client, "player_a", "a@example.com")
    u2 = _register_user(client, "player_b", "b@example.com")
    h1 = {"Authorization": f"Bearer {u1['access_token']}"}
    h2 = {"Authorization": f"Bearer {u2['access_token']}"}
    uid1 = u1["user"]["user_id"]
    uid2 = u2["user"]["user_id"]

    # Sin amistad: bloqueado en REST y en WebSocket (cierra con código 4403)
    blocked_rest = client.post(
        "/api/v1/social/chat/messages",
        headers=h1,
        json={"recipient_user_id": uid2, "content": "Hola"},
    )
    assert blocked_rest.status_code == 403

    disconnected_code: int | None = None
    try:
        with client.websocket_connect(f"/api/v1/ws/social/chat/{uid1}/{uid2}"):
            pass
    except WebSocketDisconnect as exc:
        disconnected_code = exc.code
    assert disconnected_code == 4403

    # Hacerlos amigos y verificar chat en tiempo real
    inv = client.post("/api/v1/social/friends/requests", headers=h1, json={"target_user_id": uid2}).json()
    acc = client.post(f"/api/v1/social/friends/requests/{inv['invite_id']}/respond", headers=h2, json={"accept": True})
    assert acc.status_code == 200
    assert acc.json()["status"] == "accepted"

    with client.websocket_connect(f"/api/v1/ws/social/chat/{uid1}/{uid2}") as ws:
        ws.send_text("GG en el próximo duelo")
        msg = ws.receive_json()
        assert msg["content"] == "GG en el próximo duelo"

    hist = client.get(f"/api/v1/social/chat/{uid2}", headers=h1)
    assert hist.status_code == 200
    assert len(hist.json()) == 1