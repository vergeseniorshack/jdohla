# free signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field

PresenceStatus = Literal["online", "in_duel", "looking_for_match", "away", "offline"]
MatchOutcome = Literal["win", "loss", "draw"]
NotificationKind = Literal[
    "friend_request",
    "duel_invite",
    "invite_declined",
    "chat_message",
    "friend_online",
    "system",
]

SearchScope = Literal["all", "players", "cards", "expansions", "decks"]
InviteStatus = Literal["pending", "accepted", "declined"]


class AvatarUpdateRequest(BaseModel):
    avatar_url: str = Field(min_length=4, max_length=500)


class FavoriteCardRequest(BaseModel):
    card_id: str = Field(min_length=1, max_length=120)
    card_name: str = Field(min_length=1, max_length=140)
    tcg_id: str = Field(min_length=1, max_length=40)


class GlobalFavoriteOrMostUsedCard(BaseModel):
    card_id: str
    card_name: str
    tcg_id: str
    times_in_deck: int = 0
    times_played: int = 0
    is_explicit_favorite: bool = False


class DeckOverviewItem(BaseModel):
    deck_id: str
    name: str
    tcg_id: str
    card_count: int
    expansion_codes: list[str] = Field(default_factory=list)


class ExpansionSummaryItem(BaseModel):
    expansion_code: str
    name: str
    tcg_id: str
    release_year: int
    owned_or_seen_cards: int = 0


class ExtendedDashboardMetrics(BaseModel):
    avatar_url: str
    wins: int
    losses: int
    draws: int
    decks_count: int
    expansions_count: int
    decks: list[DeckOverviewItem] = Field(default_factory=list)
    expansions: list[ExpansionSummaryItem] = Field(default_factory=list)
    favorite_or_most_used_card: GlobalFavoriteOrMostUsedCard | None = None


class UniversalSearchResultItem(BaseModel):
    category: Literal["player", "card", "expansion", "deck"]
    item_id: str
    title: str
    subtitle: str
    tcg_id: str | None = None
    is_friend: bool = False


class UniversalSearchResponse(BaseModel):
    query: str
    scope: SearchScope
    total: int
    results: list[UniversalSearchResultItem]


class NotificationItem(BaseModel):
    notification_id: str
    recipient_user_id: str
    kind: Literal["friend_request", "duel_invite", "invite_declined", "chat_message", "system"]
    title: str
    message: str
    read: bool = False
    created_at: datetime
    reference_id: str | None = None


class ChatMessageItem(BaseModel):
    message_id: str
    sender_user_id: str
    recipient_user_id: str
    content: str
    created_at: datetime

PresenceStatus = Literal["online", "in_duel", "looking_for_match", "away", "offline"]
MatchOutcome = Literal["win", "loss", "draw"]
NotificationKind = Literal[
    "friend_request",
    "duel_invite",
    "invite_declined",
    "chat_message",
    "friend_online",
    "system",
]


class FriendEntry(BaseModel):
    user_id: str
    presence: PresenceStatus = "online"
    activity_note: str | None = None
    head_to_head_wins: int = 0
    head_to_head_losses: int = 0
    head_to_head_draws: int = 0


class PresenceUpdateRequest(BaseModel):
    presence: PresenceStatus
    activity_note: str | None = Field(default=None, max_length=120)


class MatchRecordRequest(BaseModel):
    opponent_user_id: str = Field(min_length=1)
    tcg_id: str = Field(min_length=1, max_length=40)
    outcome: MatchOutcome
    deck_id: str | None = None
    cards_used: list[dict] = Field(default_factory=list)
    duration_seconds: int = Field(default=0, ge=0, le=86400)


class MatchRecordItem(BaseModel):
    match_id: str
    user_id: str
    opponent_user_id: str
    tcg_id: str
    outcome: MatchOutcome
    deck_id: str | None = None
    duration_seconds: int = 0
    played_at: datetime


class TradeWishlistEntry(BaseModel):
    entry_id: str
    user_id: str
    kind: Literal["trade_binder", "wishlist"]
    card_id: str
    card_name: str
    tcg_id: str
    notes: str | None = None


class TradeWishlistRequest(BaseModel):
    kind: Literal["trade_binder", "wishlist"]
    card_id: str = Field(min_length=1, max_length=120)
    card_name: str = Field(min_length=1, max_length=140)
    tcg_id: str = Field(min_length=1, max_length=40)
    notes: str | None = Field(default=None, max_length=240)


class NotificationPreferencesRequest(BaseModel):
    muted_kinds: list[NotificationKind] = Field(default_factory=list)
    notify_on_friend_online: bool = False