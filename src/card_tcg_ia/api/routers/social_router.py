# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel, Field

from card_tcg_ia.api.routers.auth_router import get_account_store, get_current_user
from card_tcg_ia.auth.models import UserPublicProfile
from card_tcg_ia.auth.store import UserAccountStore
from card_tcg_ia.social.models import (
    AvatarUpdateRequest,
    ChatMessageItem,
    ExtendedDashboardMetrics,
    FavoriteCardRequest,
    GlobalFavoriteOrMostUsedCard,
    MatchRecordRequest,
    NotificationPreferencesRequest,
    PresenceUpdateRequest,
    SearchScope,
    TradeWishlistRequest,
    UniversalSearchResponse,
)
from card_tcg_ia.social.service import SocialPlatformService

router = APIRouter(prefix="/api/v1", tags=["Universal Search, Social, Chat & Notifications"])
SOCIAL_SERVICE = SocialPlatformService()


class InviteTargetRequest(BaseModel):
    target_user_id: str = Field(min_length=1)
    tcg_id: str = Field(default="duel_monsters")


class InviteDecisionRequest(BaseModel):
    accept: bool


class ChatSendRequest(BaseModel):
    recipient_user_id: str = Field(min_length=1)
    content: str = Field(min_length=1, max_length=1000)


def get_social_service() -> SocialPlatformService:
    return SOCIAL_SERVICE


@router.get("/auth/me/dashboard-extended", response_model=ExtendedDashboardMetrics)
def get_extended_dashboard(
    current_user: UserPublicProfile = Depends(get_current_user),
    store: UserAccountStore = Depends(get_account_store),
    social: SocialPlatformService = Depends(get_social_service),
) -> ExtendedDashboardMetrics:
    base = store.get_dashboard(current_user.user_id)
    return social.build_extended_dashboard(
        user_id=current_user.user_id,
        preferred_tcgs=list(current_user.preferred_tcgs),
        wins=base.total_wins,
        losses=base.total_losses,
        draws=base.total_draws,
        store_card_stats=store._card_stats,
    )


@router.patch("/auth/me/avatar")
def update_my_avatar(
    payload: AvatarUpdateRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    social: SocialPlatformService = Depends(get_social_service),
) -> dict[str, str]:
    url = social.set_avatar(current_user.user_id, payload.avatar_url)
    return {"avatar_url": url}


@router.post("/auth/me/favorite-card", response_model=GlobalFavoriteOrMostUsedCard)
def set_my_favorite_card(
    payload: FavoriteCardRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    social: SocialPlatformService = Depends(get_social_service),
) -> GlobalFavoriteOrMostUsedCard:
    return social.set_explicit_favorite_card(
        current_user.user_id,
        payload.card_id,
        payload.card_name,
        payload.tcg_id,
    )


@router.get("/search", response_model=UniversalSearchResponse)
def universal_search_endpoint(
    q: str = Query(default=""),
    scope: SearchScope = Query(default="all"),
    tcg_id: str | None = Query(default=None),
    only_friends: bool = Query(default=False),
    sort_by: Literal["relevance", "title"] = Query(default="relevance"),
    current_user: UserPublicProfile = Depends(get_current_user),
    store: UserAccountStore = Depends(get_account_store),
    social: SocialPlatformService = Depends(get_social_service),
) -> UniversalSearchResponse:
    users_map: dict = {}
    if isinstance(getattr(store, "_users", None), dict):
        users_map.update(store._users)
    if hasattr(store, "list_users") and callable(store.list_users):
        for item in store.list_users():
            uid = getattr(item, "user_id", None) or (
                item.get("user_id") if isinstance(item, dict) else None
            )
            if uid:
                users_map.setdefault(str(uid), item)
    return social.universal_search(
        requester_id=current_user.user_id,
        query=q,
        scope=scope,
        users_by_id=users_map,
        tcg_id=tcg_id,
        only_friends=only_friends,
        sort_by=sort_by,
    )


@router.get("/social/friends")
def get_my_friends(
    current_user: UserPublicProfile = Depends(get_current_user),
    social: SocialPlatformService = Depends(get_social_service),
) -> list[dict]:
    return [f.model_dump(mode="json") for f in social.list_friends(current_user.user_id)]


@router.delete("/social/friends/{friend_user_id}")
def delete_my_friend(
    friend_user_id: str,
    current_user: UserPublicProfile = Depends(get_current_user),
    social: SocialPlatformService = Depends(get_social_service),
) -> dict[str, bool]:
    removed = social.remove_friend(current_user.user_id, friend_user_id)
    return {"removed": removed}


@router.post("/social/blocks/{target_user_id}")
def block_target_user(
    target_user_id: str,
    current_user: UserPublicProfile = Depends(get_current_user),
    social: SocialPlatformService = Depends(get_social_service),
) -> dict:
    try:
        return social.block_user(current_user.user_id, target_user_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.delete("/social/blocks/{target_user_id}")
def unblock_target_user(
    target_user_id: str,
    current_user: UserPublicProfile = Depends(get_current_user),
    social: SocialPlatformService = Depends(get_social_service),
) -> dict:
    return social.unblock_user(current_user.user_id, target_user_id)


@router.patch("/social/presence")
def update_my_presence(
    payload: PresenceUpdateRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    social: SocialPlatformService = Depends(get_social_service),
) -> dict:
    return social.set_presence(current_user.user_id, payload.presence, payload.activity_note)


@router.post("/social/friends/requests")
def create_friend_request(
    payload: InviteTargetRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    store: UserAccountStore = Depends(get_account_store),
    social: SocialPlatformService = Depends(get_social_service),
) -> dict:
    try:
        return social.send_friend_request(
            current_user.user_id,
            payload.target_user_id,
            current_user.alias,
            users_by_id=store._users,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/social/friends/requests/{invite_id}/respond")
def respond_friend_request(
    invite_id: str,
    payload: InviteDecisionRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    social: SocialPlatformService = Depends(get_social_service),
) -> dict:
    try:
        return social.respond_friend_invite(
            invite_id, current_user.user_id, payload.accept, current_user.alias
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/social/duels/invites")
def create_duel_invite(
    payload: InviteTargetRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    store: UserAccountStore = Depends(get_account_store),
    social: SocialPlatformService = Depends(get_social_service),
) -> dict:
    try:
        return social.send_duel_invite(
            current_user.user_id,
            payload.target_user_id,
            payload.tcg_id,
            current_user.alias,
            users_by_id=store._users,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/social/duels/invites/{invite_id}/respond")
def respond_duel_invite(
    invite_id: str,
    payload: InviteDecisionRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    social: SocialPlatformService = Depends(get_social_service),
) -> dict:
    try:
        return social.respond_duel_invite(
            invite_id, current_user.user_id, payload.accept, current_user.alias
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/social/matches")
def create_match_record(
    payload: MatchRecordRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    social: SocialPlatformService = Depends(get_social_service),
) -> dict:
    rec = social.record_match(
        user_id=current_user.user_id,
        opponent_user_id=payload.opponent_user_id,
        tcg_id=payload.tcg_id,
        outcome=payload.outcome,
        deck_id=payload.deck_id,
        duration_seconds=payload.duration_seconds,
    )
    return rec.model_dump(mode="json")


@router.get("/social/matches")
def get_my_match_history(
    opponent_user_id: str | None = Query(default=None),
    current_user: UserPublicProfile = Depends(get_current_user),
    social: SocialPlatformService = Depends(get_social_service),
) -> list[dict]:
    items = social.list_match_history(current_user.user_id, opponent_user_id=opponent_user_id)
    return [m.model_dump(mode="json") for m in items]


@router.post("/social/binder-wishlist")
def add_binder_or_wishlist(
    payload: TradeWishlistRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    social: SocialPlatformService = Depends(get_social_service),
) -> dict:
    entry = social.add_trade_wishlist_entry(
        user_id=current_user.user_id,
        kind=payload.kind,
        card_id=payload.card_id,
        card_name=payload.card_name,
        tcg_id=payload.tcg_id,
        notes=payload.notes,
    )
    return entry.model_dump(mode="json")


@router.get("/social/binder-wishlist/{target_user_id}")
def view_user_binder_wishlist(
    target_user_id: str,
    current_user: UserPublicProfile = Depends(get_current_user),
    social: SocialPlatformService = Depends(get_social_service),
) -> list[dict]:
    try:
        items = social.get_friend_trade_wishlist(current_user.user_id, target_user_id)
        return [w.model_dump(mode="json") for w in items]
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.post("/social/chat/messages", response_model=ChatMessageItem)
def send_chat_message(
    payload: ChatSendRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    social: SocialPlatformService = Depends(get_social_service),
) -> ChatMessageItem:
    try:
        return social.send_friend_chat_message(
            current_user.user_id, current_user.alias, payload.recipient_user_id, payload.content
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.get("/social/chat/{friend_user_id}", response_model=list[ChatMessageItem])
def get_friend_chat_history(
    friend_user_id: str,
    current_user: UserPublicProfile = Depends(get_current_user),
    social: SocialPlatformService = Depends(get_social_service),
) -> list[ChatMessageItem]:
    if not social.are_friends(current_user.user_id, friend_user_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="El chat solo está habilitado entre amigos.",
        )
    return social.list_chat_with_friend(current_user.user_id, friend_user_id)


@router.websocket("/ws/social/chat/{user_id}/{friend_id}")
async def friend_chat_websocket(
    websocket: WebSocket,
    user_id: str,
    friend_id: str,
) -> None:
    if not SOCIAL_SERVICE.are_friends(user_id, friend_id):
        await websocket.close(code=4403)
        return
    await websocket.accept()
    try:
        while True:
            raw_text = await websocket.receive_text()
            if not SOCIAL_SERVICE.are_friends(user_id, friend_id):
                await websocket.send_json({"error": "Solo puedes chatear con amigos."})
                break
            msg = SOCIAL_SERVICE.send_friend_chat_message(user_id, user_id, friend_id, raw_text)
            await websocket.send_json(msg.model_dump(mode="json"))
    except WebSocketDisconnect:
        return


@router.get("/notifications")
def list_my_notifications(
    current_user: UserPublicProfile = Depends(get_current_user),
    social: SocialPlatformService = Depends(get_social_service),
) -> dict:
    unread_count, items = social.list_notifications(current_user.user_id)
    return {"unread_count": unread_count, "items": [i.model_dump(mode="json") for i in items]}


@router.post("/notifications/{notification_id}/read")
def mark_single_notification_read(
    notification_id: str,
    current_user: UserPublicProfile = Depends(get_current_user),
    social: SocialPlatformService = Depends(get_social_service),
) -> dict[str, bool]:
    ok = social.mark_notification_read(current_user.user_id, notification_id)
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notificación no encontrada.")
    return {"read": True}


@router.post("/notifications/read-all")
def mark_all_notifications_read_endpoint(
    current_user: UserPublicProfile = Depends(get_current_user),
    social: SocialPlatformService = Depends(get_social_service),
) -> dict[str, int]:
    marked = social.mark_all_notifications_read(current_user.user_id)
    return {"marked_read": marked}


@router.get("/notifications/preferences")
def get_my_notification_preferences(
    current_user: UserPublicProfile = Depends(get_current_user),
    social: SocialPlatformService = Depends(get_social_service),
) -> dict:
    return social.get_notification_preferences(current_user.user_id)


@router.put("/notifications/preferences")
def update_my_notification_preferences(
    payload: NotificationPreferencesRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    social: SocialPlatformService = Depends(get_social_service),
) -> dict:
    return social.set_notification_preferences(
        current_user.user_id, payload.muted_kinds, payload.notify_on_friend_online
    )


@router.post("/notifications/clear-read")
def clear_my_read_notifications(
    current_user: UserPublicProfile = Depends(get_current_user),
    social: SocialPlatformService = Depends(get_social_service),
) -> dict[str, int]:
    removed = social.clear_read_notifications(current_user.user_id)
    return {"removed": removed}