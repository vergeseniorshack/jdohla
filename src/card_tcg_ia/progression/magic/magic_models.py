# free signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

MagicWildcardRarity = Literal["C", "U", "R", "M"]
MagicFeatureKey = Literal[
    "casual_play",
    "sparky_bot_match",
    "pack_store",
    "wildcard_crafting",
    "extra_deck_slots",
    "ranked_constructed",
    "brawl_commander_mode",
    "premier_draft_events",
    "midweek_magic_events",
]


class MagicWallet(BaseModel):
    gold: int = 2500
    gems: int = 800
    draft_tokens: int = 0
    vault_progress_pct: float = 0.0
    wildcards: dict[MagicWildcardRarity, int] = Field(
        default_factory=lambda: {"C": 4, "U": 4, "R": 2, "M": 1}
    )


class MagicDailyQuest(BaseModel):
    quest_id: str
    description: str
    metric: Literal["spells_cast", "lands_played", "creatures_attacked", "matches_won"]
    target: int
    current: int = 0
    completed: bool = False
    reward_gold: Literal[500, 750] = 500
    reward_mastery_xp: int = 500
    claimed: bool = False


class PlaneswalkerAvatarStatus(BaseModel):
    avatar_id: str
    name: str
    mana_colors: list[Literal["W", "U", "B", "R", "G"]]
    unlock_level: int = 1
    unlocked: bool = False


class MagicFeatureUnlockStatus(BaseModel):
    feature: MagicFeatureKey
    title: str
    required_level: int
    unlocked: bool


class MagicSetMasteryStatus(BaseModel):
    set_name: str = "Foundations — Multiverse Mastery"
    tier: int = 1
    max_tier: int = 60
    xp: int = 0
    xp_per_tier: int = 1000
    is_mastery_pass_unlocked: bool = False
    mastery_orbs: int = 0


class MagicPlaneswalkerOverview(BaseModel):
    tcg_id: str = "magic"
    world_name: str = "MTG Arena Planeswalker Sanctum"
    spark_level: int = 1
    max_spark_level: int = 100
    spark_xp: int = 0
    xp_to_next_level: int = 100
    active_avatar_id: str
    current_win_streak: int = 0
    rerolls_available: int = 1
    wallet: MagicWallet
    set_mastery: MagicSetMasteryStatus
    quests: list[MagicDailyQuest]
    avatars: list[PlaneswalkerAvatarStatus]
    features: list[MagicFeatureUnlockStatus]


class SelectPlaneswalkerRequest(BaseModel):
    avatar_id: str = Field(min_length=1)


class MagicMatchProgressRequest(BaseModel):
    outcome: Literal["win", "loss", "draw"]
    spells_cast: int = Field(default=5, ge=0, le=150)
    lands_played: int = Field(default=4, ge=0, le=60)
    creatures_attacked: int = Field(default=3, ge=0, le=150)

MagicAchievementTier = Literal["spark", "silver", "gold", "mythic"]


class MagicMatchEvaluationRequest(BaseModel):
    outcome: Literal["win", "loss", "draw"]
    turns_taken: int = Field(default=7, ge=1, le=200)
    life_remaining: int = Field(default=20, ge=0, le=9999)
    spells_cast: int = Field(default=6, ge=0, le=150)
    max_spells_single_turn: int = Field(default=2, ge=0, le=50)
    lands_played: int = Field(default=5, ge=0, le=60)
    creatures_attacked: int = Field(default=3, ge=0, le=150)
    creature_spells_cast: int = Field(default=3, ge=0, le=100)
    planeswalker_ultimates_used: int = Field(default=0, ge=0, le=10)
    mill_victory: bool = False
    poison_victory: bool = False
    max_noncombat_damage_turn: int = Field(default=0, ge=0, le=500)


class MagicScoreItem(BaseModel):
    label: str
    points: int


class MagicDailyWinReward(BaseModel):
    daily_win_number: int
    weekly_win_number: int
    gold_awarded: int = 0
    mastery_xp_awarded: int = 0
    icr_card_id: str | None = None
    icr_rarity: MagicWildcardRarity | None = None


class MagicAchievementStatus(BaseModel):
    achievement_id: str
    name: str
    category: str
    description: str
    tier: MagicAchievementTier
    reward_gold: int
    reward_gems: int = 0
    granted_title: str
    unlocked: bool = False


class EquipMagicTitleRequest(BaseModel):
    title: str = Field(min_length=1, max_length=80)


class MagicAchievementOverview(BaseModel):
    equipped_title: str = "Novice Planeswalker"
    unlocked_titles: list[str] = Field(default_factory=list)
    daily_wins: int = 0
    max_daily_wins: int = 15
    weekly_wins: int = 0
    max_weekly_wins: int = 15
    total_unlocked: int = 0
    total_achievements: int = 0
    achievements: list[MagicAchievementStatus] = Field(default_factory=list)


class MagicMatchEvaluationResponse(BaseModel):
    total_score: int
    planeswalker_grade: Literal["C", "B", "A", "S", "Mythic"]
    breakdown: list[MagicScoreItem]
    win_wheel_reward: MagicDailyWinReward | None = None
    newly_unlocked_achievements: list[MagicAchievementStatus]
    match_progress: dict

MagicMatchFormat = Literal["standard_bo1", "standard_bo3", "brawl_commander"]
MagicQueueMode = Literal["play", "ranked"]
MagicRankTier = Literal["Bronze", "Silver", "Gold", "Platinum", "Diamond", "Mythic"]
SparkyChallengeDifficulty = Literal["sparky_practice", "color_challenge", "planeswalker_boss"]


class MagicRankedProfile(BaseModel):
    tier: MagicRankTier = "Bronze"
    division: int = 4  # 4..1 (0 cuando está en Mythic)
    pips: int = 0
    pips_per_division: int = 6
    rank_label: str = "Bronze 4"
    mmr: int = 1200
    mythic_percentile: int | None = None
    mythic_leaderboard_number: int | None = None
    season_wins: int = 0
    season_losses: int = 0
    reached_mythic: bool = False


class MagicMatchmakingRequest(BaseModel):
    mode: MagicQueueMode = "play"
    match_format: MagicMatchFormat = "standard_bo1"
    deck_id: str = Field(default="mtg-starter-1", min_length=1)


class MagicBotChallengeRequest(BaseModel):
    challenge_id: str = Field(min_length=1)
    difficulty: SparkyChallengeDifficulty = "sparky_practice"
    match_format: MagicMatchFormat = "standard_bo1"
    deck_id: str = Field(default="mtg-starter-1", min_length=1)


class MagicMatchRoom(BaseModel):
    room_id: str
    mode: Literal["play", "ranked", "bot_challenge"]
    match_format: MagicMatchFormat
    starting_life: int
    best_of: Literal[1, 3] = 1
    player1_id: str
    player2_id: str
    is_ai_match: bool = False
    bot_difficulty: SparkyChallengeDifficulty | None = None
    status: Literal["active", "completed"] = "active"
    winner_id: str | None = None


class MagicQueueResponse(BaseModel):
    status: Literal["searching", "matched"]
    queue_ticket_id: str | None = None
    room: MagicMatchRoom | None = None


class CompleteMagicRoomRequest(BaseModel):
    winner_user_id: str | None = None
    turns_taken: int = Field(default=7, ge=1, le=200)
    winner_life_remaining: int = Field(default=14, ge=0, le=9999)
    spells_cast: int = Field(default=7, ge=0, le=150)
    max_spells_single_turn: int = Field(default=3, ge=0, le=50)
    lands_played: int = Field(default=6, ge=0, le=60)
    creatures_attacked: int = Field(default=4, ge=0, le=150)
    creature_spells_cast: int = Field(default=3, ge=0, le=100)
    planeswalker_ultimates_used: int = Field(default=0, ge=0, le=10)
    mill_victory: bool = False
    poison_victory: bool = False
    max_noncombat_damage_turn: int = Field(default=4, ge=0, le=500)

ManaColor = Literal["W", "U", "B", "R", "G"]
MagicCardCategory = Literal[
    "legendary_commander",
    "creature",
    "instant_sorcery",
    "artifact_enchantment",
    "planeswalker",
    "nonbasic_land",
    "basic_land",
]


class MagicSetSummary(BaseModel):
    set_id: str
    name: str
    pack_cost_gold: int = 1000
    pack_cost_gems: int = 200
    cards_per_pack: int = 8
    featured_cards: list[str]


class WildcardWheelStatus(BaseModel):
    packs_opened_total: int = 0
    uncommon_track_progress: int = 0  # 0..6
    rare_mythic_track_progress: int = 0  # 0..6


class OpenMagicPacksRequest(BaseModel):
    set_id: str = Field(min_length=1)
    packs_count: int = Field(default=1, ge=1, le=10)
    payment_method: Literal["gold", "gems"] = "gold"


class OpenMagicPacksResponse(BaseModel):
    set_id: str
    packs_opened: int
    payment_method: str
    amount_spent: int
    pulled_cards: list[dict]
    wheel_wildcards_earned: dict[MagicWildcardRarity, int]
    duplicate_gems_earned: int
    vault_progress_added: float
    wildcard_wheel: WildcardWheelStatus
    wallet: MagicWallet


class CraftMagicCardRequest(BaseModel):
    card_id: str = Field(min_length=1)
    copies: int = Field(default=1, ge=1, le=4)


class MagicDeckSaveRequest(BaseModel):
    deck_id: str = Field(min_length=1, max_length=60)
    name: str = Field(min_length=1, max_length=80)
    match_format: MagicMatchFormat = "standard_bo1"
    commander_id: str | None = None
    main_deck_ids: list[str] = Field(min_length=1)
    sideboard_ids: list[str] = Field(default_factory=list)


class MagicDeckRecord(BaseModel):
    deck_id: str
    name: str
    match_format: MagicMatchFormat
    commander_id: str | None = None
    main_deck_ids: list[str]
    sideboard_ids: list[str]
    total_main_count: int
    sideboard_count: int
    color_identity: list[ManaColor]


class MagicCollectionOverview(BaseModel):
    total_unique_cards: int
    total_copies: int
    max_deck_slots: int
    vault_ready_to_open: bool
    wildcard_wheel: WildcardWheelStatus
    cards: dict[str, int]
    decks: list[MagicDeckRecord]