# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

TicketRarity = Literal["N", "R", "SR", "UR"]
YgoFeatureKey = Literal[
    "casual_duels",
    "gate_lv10",
    "card_shop_boxes",
    "gate_lv30",
    "extra_deck_slots",
    "ranked_pvp",
    "card_trader",
    "gate_lv40_bosses",
    "kc_cup_events",
]


class YgoWallet(BaseModel):
    gems: int = 500
    gold: int = 5000
    gate_keys: int = 100
    tickets: dict[TicketRarity, int] = Field(
        default_factory=lambda: {"N": 2, "R": 1, "SR": 1, "UR": 0}
    )


class StageMissionProgress(BaseModel):
    mission_id: str
    description: str
    metric: Literal["duels_played", "duels_won", "win_streak", "cards_played"]
    target: int
    current: int = 0
    completed: bool = False
    reward_gems: int = 25
    claimed: bool = False


class CharacterProgress(BaseModel):
    character_id: str
    name: str
    unlocked: bool = False
    unlock_stage: int = 1
    level: int = 1
    max_level: int = 45
    xp: int = 0
    xp_to_next_level: int = 100
    unlocked_skills: list[str] = Field(default_factory=list)
    equipped_skill: str | None = None


class FeatureUnlockStatus(BaseModel):
    feature: YgoFeatureKey
    title: str
    required_stage: int
    unlocked: bool


class YgoWorldOverview(BaseModel):
    tcg_id: str = "duel_monsters"
    world_name: str = "Duel World (DM)"
    stage: int = 1
    max_stage: int = 30
    active_character_id: str
    current_win_streak: int = 0
    wallet: YgoWallet
    missions: list[StageMissionProgress]
    can_advance_stage: bool
    characters: list[CharacterProgress]
    features: list[FeatureUnlockStatus]


class SelectCharacterRequest(BaseModel):
    character_id: str = Field(min_length=1)


class EquipSkillRequest(BaseModel):
    character_id: str = Field(min_length=1)
    skill_name: str = Field(min_length=1)


class DuelProgressEventRequest(BaseModel):
    outcome: Literal["win", "loss", "draw"]
    cards_played: int = Field(default=3, ge=0, le=200)
    is_gate_duel: bool = False

TrophyRarity = Literal["bronze", "silver", "gold", "prismatic"]


class DuelAssessmentRequest(BaseModel):
    outcome: Literal["win", "loss", "draw"]
    turns_taken: int = Field(default=6, ge=1, le=200)
    lp_remaining: int = Field(default=4000, ge=0, le=99999)
    starting_lp: int = Field(default=4000, ge=1000, le=99999)
    comeback_victory: bool = False
    max_single_damage: int = Field(default=1500, ge=0, le=999999)
    deck_out_win: bool = False
    cards_played: int = Field(default=4, ge=0, le=200)
    spells_activated: int = Field(default=1, ge=0, le=100)
    traps_activated: int = Field(default=0, ge=0, le=100)
    special_summons: int = Field(default=1, ge=0, le=100)
    tribute_summons: int = Field(default=0, ge=0, le=100)
    prismatic_cards_played: int = Field(default=0, ge=0, le=50)
    is_gate_duel: bool = False


class AssessmentBreakdownItem(BaseModel):
    label: str
    points: int


class ChestRewardItem(BaseModel):
    chest_index: int
    reward_type: Literal["gems", "gold", "gate_keys", "ticket"]
    amount: int
    ticket_rarity: TicketRarity | None = None
    label: str


class YgoTrophyStatus(BaseModel):
    trophy_id: str
    name: str
    description: str
    rarity: TrophyRarity
    reward_gems: int
    granted_title: str
    unlocked: bool = False


class EquipTitleRequest(BaseModel):
    title: str = Field(min_length=1, max_length=80)


class YgoTrophyOverview(BaseModel):
    equipped_title: str | None = None
    unlocked_titles: list[str] = Field(default_factory=list)
    total_unlocked: int = 0
    total_trophies: int = 0
    trophies: list[YgoTrophyStatus] = Field(default_factory=list)


class DuelAssessmentResponse(BaseModel):
    total_score: int
    chests_earned: int
    breakdown: list[AssessmentBreakdownItem]
    rewards: list[ChestRewardItem]
    newly_unlocked_trophies: list[YgoTrophyStatus]
    duel_progress: dict

YgoDuelFormat = Literal["speed_duel", "master_duel"]
YgoQueueMode = Literal["casual", "ranked"]
GateLevel = Literal[10, 20, 30, 40]


class YgoRankedProfile(BaseModel):
    tier: Literal[
        "Rookie", "Bronze", "Silver", "Gold", "Platinum", "Legend", "King of Games"
    ] = "Rookie"
    division: int = 1  # 1..3 (0 cuando es King of Games)
    rank_label: str = "Rookie 1"
    mmr: int = 1000
    season_wins: int = 0
    season_losses: int = 0
    ranked_win_streak: int = 0
    net_wins_in_division: int = 0
    reached_kog: bool = False


class MatchmakingEnqueueRequest(BaseModel):
    mode: YgoQueueMode = "casual"
    duel_format: YgoDuelFormat = "speed_duel"
    deck_id: str = Field(default="deck-1", min_length=1)


class GateChallengeRequest(BaseModel):
    legendary_duelist_id: str = Field(min_length=1)
    gate_level: GateLevel = 10
    reward_multiplier: Literal[1, 2, 3] = 1
    duel_format: YgoDuelFormat = "speed_duel"
    deck_id: str = Field(default="deck-1", min_length=1)


class YgoDuelRoom(BaseModel):
    room_id: str
    mode: Literal["casual", "ranked", "ai_gate"]
    duel_format: YgoDuelFormat
    starting_lp: int
    player1_id: str
    player2_id: str  # En ai_gate es "ai:<legendary_duelist_id>:lv<gate_level>"
    is_ai_duel: bool = False
    gate_level: GateLevel | None = None
    reward_multiplier: int = 1
    status: Literal["active", "completed"] = "active"
    winner_id: str | None = None


class MatchmakingQueueResponse(BaseModel):
    status: Literal["searching", "matched"]
    queue_ticket_id: str | None = None
    room: YgoDuelRoom | None = None


class CompleteRoomDuelRequest(BaseModel):
    winner_user_id: str | None = None  # None = empate
    turns_taken: int = Field(default=5, ge=1, le=200)
    lp_remaining: int = Field(default=4000, ge=0, le=99999)
    comeback_victory: bool = False
    max_single_damage: int = Field(default=2500, ge=0, le=999999)
    cards_played: int = Field(default=5, ge=0, le=200)
    spells_activated: int = Field(default=1, ge=0, le=100)
    traps_activated: int = Field(default=1, ge=0, le=100)
    special_summons: int = Field(default=1, ge=0, le=100)

class YgoBoxSummary(BaseModel):
    box_id: str
    name: str
    pack_cost_gems: int = 50
    cards_per_pack: int = 3
    remaining_packs: int
    total_packs: int
    remaining_by_rarity: dict[TicketRarity, int]
    remaining_pool: dict[str, int]


class OpenBoxPacksRequest(BaseModel):
    box_id: str = Field(min_length=1)
    packs_count: int = Field(default=1, ge=1, le=10)


class OpenBoxPacksResponse(BaseModel):
    box_id: str
    packs_opened: int
    gems_spent: int
    pulled_cards: list[dict]
    remaining_packs: int
    wallet: YgoWallet


class RedeemTicketRequest(BaseModel):
    rarity: TicketRarity
    card_id: str = Field(min_length=1)


class CardTraderOffer(BaseModel):
    offer_id: str
    card_id: str
    card_name: str
    rarity: TicketRarity
    gold_cost: int


class CardTraderBuyRequest(BaseModel):
    offer_id: str = Field(min_length=1)


class YgoDeckSaveRequest(BaseModel):
    deck_id: str = Field(min_length=1, max_length=60)
    name: str = Field(min_length=1, max_length=80)
    duel_format: YgoDuelFormat = "speed_duel"
    card_ids: list[str] = Field(min_length=1)


class YgoDeckRecord(BaseModel):
    deck_id: str
    name: str
    duel_format: YgoDuelFormat
    card_ids: list[str]
    card_count: int


class YgoCollectionOverview(BaseModel):
    total_unique_cards: int
    total_copies: int
    max_deck_slots: int
    cards: dict[str, int]
    decks: list[YgoDeckRecord]