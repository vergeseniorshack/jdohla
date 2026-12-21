# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

from card_tcg_ia.settings.models import AuthProvider, TcgId

LobbyTabId = Literal["gate", "pvp_arena", "store", "inventory"]
LobbyUtilityId = Literal["gift_box", "news", "social", "settings"]
NewsCategory = Literal["news", "update", "event", "banlist"]
MatchMode = Literal["pvp", "training"]
ReportReason = Literal["slow_play", "harassment", "cheating_suspicion", "disconnect_abuse"]


# ---------------------------------------------------------------------------
# Lobby (Home)
# ---------------------------------------------------------------------------

class LobbyBottomTab(BaseModel):
    tab_id: LobbyTabId
    label: str
    subtitle: str
    route_key: str
    badge_count: int = 0


class LobbyUtilityItem(BaseModel):
    utility_id: LobbyUtilityId
    label: str
    badge_count: int = 0


class LobbyMissionSummary(BaseModel):
    progress_title: str
    current_stage: int = 0
    pending_missions_count: int = 0
    active_character_name: str
    active_character_level: int = 0


class NewsEventItem(BaseModel):
    item_id: str
    tcg_id: TcgId
    category: NewsCategory
    title: str
    summary: str
    active: bool = True
    published_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class InboxGiftItem(BaseModel):
    gift_id: str
    tcg_id: TcgId
    title: str
    reward_type: str
    amount: int = Field(ge=1)
    claimed: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class LobbyMenuResponse(BaseModel):
    tcg_id: TcgId
    user_id: str
    auth_provider: AuthProvider
    world_title: str
    mission_hud: LobbyMissionSummary
    utilities: list[LobbyUtilityItem]
    bottom_tabs: list[LobbyBottomTab]
    active_events: list[NewsEventItem]
    training_mentor_label: str


# ---------------------------------------------------------------------------
# Partida en Línea (In-Match)
# ---------------------------------------------------------------------------

class EmoteDefinition(BaseModel):
    emote_id: str
    label: str
    category: Literal["common", "themed"] = "common"


class MatchTacticalControl(BaseModel):
    control_id: str
    label: str
    control_type: Literal["toggle", "cycle", "panel"]
    current_value: Any


class MatchMenuResponse(BaseModel):
    tcg_id: TcgId
    mode: MatchMode
    confirm_concede: bool
    opponent_muted: bool = False
    training_mentor_enabled: bool = False
    tactical_controls: list[MatchTacticalControl]
    inspectable_zones: list[str]
    emotes: list[EmoteDefinition]


# ---------------------------------------------------------------------------
# Acciones en Partida (Emotes, Silencio, Rendición, Reporte)
# ---------------------------------------------------------------------------

class MatchEmoteEvent(BaseModel):
    game_id: str
    tcg_id: TcgId
    sender_user_id: str
    emote_id: str
    label: str
    sent_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class MatchReportRecord(BaseModel):
    report_id: str
    game_id: str
    tcg_id: TcgId
    reporter_user_id: str
    reported_user_id: str
    reason: ReportReason
    details: str = Field(default="", max_length=300)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))