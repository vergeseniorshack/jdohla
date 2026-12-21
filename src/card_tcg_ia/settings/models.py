# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field

TcgId = Literal["duel_monsters", "pokemon", "magic"]
AuthProvider = Literal["local", "google", "microsoft", "facebook", "apple"]


# ---------------------------------------------------------------------------
# Capa 1: Perfil y Cuenta (Global del usuario)
# ---------------------------------------------------------------------------

class PrivacySettings(BaseModel):
    friend_requests: Literal["everyone", "friends_of_friends", "nobody"] = "everyone"
    duel_invites: Literal["everyone", "friends_only", "nobody"] = "everyone"
    show_match_history: bool = True
    show_public_decks: bool = True
    do_not_disturb_in_match: bool = True


class NotificationSettings(BaseModel):
    duel_invites: bool = True
    tournaments: bool = True
    p2p_trades: bool = True
    email_digest: bool = False


class ProfileSettings(BaseModel):
    display_name: str = Field(default="Duelista", min_length=2, max_length=32)
    avatar_url: str | None = Field(default=None, max_length=300)
    avatar_frame: str = Field(default="default", max_length=40)
    bio: str = Field(default="", max_length=160)
    locale: Literal["es", "en", "pt"] = "es"
    timezone: str = Field(default="UTC", max_length=64)
    sync_social_avatar: bool = True
    privacy: PrivacySettings = Field(default_factory=PrivacySettings)
    notifications: NotificationSettings = Field(default_factory=NotificationSettings)


class ProfileSettingsPatch(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=32)
    avatar_url: str | None = Field(default=None, max_length=300)
    avatar_frame: str | None = Field(default=None, max_length=40)
    bio: str | None = Field(default=None, max_length=160)
    locale: Literal["es", "en", "pt"] | None = None
    timezone: str | None = Field(default=None, max_length=64)
    sync_social_avatar: bool | None = None
    privacy: PrivacySettings | None = None
    notifications: NotificationSettings | None = None


# ---------------------------------------------------------------------------
# Capa 2: Ajustes Generales del Juego (Cross-TCG)
# ---------------------------------------------------------------------------

class GeneralGameSettings(BaseModel):
    # Video y UI
    theme: Literal["dark", "light", "high_contrast"] = "dark"
    card_text_scale: Literal["sm", "md", "lg"] = "md"
    animation_speed: Literal["normal", "fast", "reduced"] = "normal"
    show_latency_hud: bool = False

    # Audio
    master_volume: int = Field(default=80, ge=0, le=100)
    music_volume: int = Field(default=60, ge=0, le=100)
    sfx_volume: int = Field(default=85, ge=0, le=100)
    mute_in_background: bool = True

    # Gameplay común
    confirm_concede: bool = True
    confirm_end_turn_with_actions: bool = True
    show_turn_timer: bool = True
    auto_sort_hand: bool = True

    # IA y Training Mentor
    mentor_detail_level: Literal["concise", "didactic", "technical"] = "didactic"
    mentor_language: Literal["es", "en", "pt"] = "es"
    preferred_ai_provider: str = Field(default="byok-generic", max_length=64)
    confirm_before_ai_quota_use: bool = False


class GeneralGameSettingsPatch(BaseModel):
    theme: Literal["dark", "light", "high_contrast"] | None = None
    card_text_scale: Literal["sm", "md", "lg"] | None = None
    animation_speed: Literal["normal", "fast", "reduced"] | None = None
    show_latency_hud: bool | None = None
    master_volume: int | None = Field(default=None, ge=0, le=100)
    music_volume: int | None = Field(default=None, ge=0, le=100)
    sfx_volume: int | None = Field(default=None, ge=0, le=100)
    mute_in_background: bool | None = None
    confirm_concede: bool | None = None
    confirm_end_turn_with_actions: bool | None = None
    show_turn_timer: bool | None = None
    auto_sort_hand: bool | None = None
    mentor_detail_level: Literal["concise", "didactic", "technical"] | None = None
    mentor_language: Literal["es", "en", "pt"] | None = None
    preferred_ai_provider: str | None = Field(default=None, max_length=64)
    confirm_before_ai_quota_use: bool | None = None


# ---------------------------------------------------------------------------
# Capa 3: Ajustes Propios de cada TCG
# ---------------------------------------------------------------------------

class DuelMonstersSettings(BaseModel):
    chain_response_mode: Literal["AUTO", "ON", "OFF"] = "AUTO"
    manual_segoc_order: bool = False
    highlight_link_pendulum_zones: bool = True
    skip_repeat_summon_animations: bool = False


class PokemonSettings(BaseModel):
    confirm_evolve_or_retreat: bool = True
    show_weakness_resistance_badges: bool = True
    quick_prize_cards_view: bool = True
    suggest_basic_energy_attachment: bool = True


class MagicSettings(BaseModel):
    full_control_mode: bool = False
    auto_tap_lands: bool = True
    auto_order_triggers: bool = True
    phase_stops: list[Literal["upkeep", "draw", "main1", "combat", "main2", "end"]] = Field(
        default_factory=lambda: ["main1", "combat"]
    )


class TcgSettingsBundle(BaseModel):
    duel_monsters: DuelMonstersSettings = Field(default_factory=DuelMonstersSettings)
    pokemon: PokemonSettings = Field(default_factory=PokemonSettings)
    magic: MagicSettings = Field(default_factory=MagicSettings)


class EffectiveUserSettings(BaseModel):
    user_id: str
    auth_provider: AuthProvider = "local"
    profile: ProfileSettings = Field(default_factory=ProfileSettings)
    game: GeneralGameSettings = Field(default_factory=GeneralGameSettings)
    tcg: TcgSettingsBundle = Field(default_factory=TcgSettingsBundle)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))