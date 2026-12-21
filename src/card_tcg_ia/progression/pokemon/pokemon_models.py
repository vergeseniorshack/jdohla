# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

PokemonFeatureKey = Literal[
    "casual_matches",
    "solo_battles_beginner",
    "booster_shop",
    "card_crafting",
    "extra_deck_slots",
    "ranked_ladder",
    "wonder_pick",
    "solo_battles_master",
    "league_tournaments",
]


class PokemonWallet(BaseModel):
    crystals: int = 600
    trade_credits: int = 1500
    pack_hourglasses: int = 24


class PokemonQuestProgress(BaseModel):
    quest_id: str
    description: str
    metric: Literal["matches_played", "matches_won", "prizes_taken", "evolutions_played"]
    target: int
    current: int = 0
    completed: bool = False
    reward_crystals: int = 60
    reward_bp_xp: int = 150
    claimed: bool = False


class PokemonPartnerStatus(BaseModel):
    partner_id: str
    name: str
    element_type: str
    unlock_level: int = 1
    unlocked: bool = False


class PokemonFeatureUnlockStatus(BaseModel):
    feature: PokemonFeatureKey
    title: str
    required_level: int
    unlocked: bool


class PokemonBattlePassStatus(BaseModel):
    season_name: str = "Scarlet & Violet — Stellar Crown Pass"
    tier: int = 1
    max_tier: int = 50
    xp: int = 0
    xp_per_tier: int = 200
    is_premium: bool = False


class PokemonTrainerOverview(BaseModel):
    tcg_id: str = "pokemon"
    world_name: str = "Pokémon TCG Live & Pocket Hub"
    trainer_level: int = 1
    max_trainer_level: int = 100
    trainer_xp: int = 0
    xp_to_next_level: int = 100
    active_partner_id: str
    current_win_streak: int = 0
    wallet: PokemonWallet
    battle_pass: PokemonBattlePassStatus
    quests: list[PokemonQuestProgress]
    partners: list[PokemonPartnerStatus]
    features: list[PokemonFeatureUnlockStatus]


class SelectPartnerRequest(BaseModel):
    partner_id: str = Field(min_length=1)


class PokemonMatchProgressRequest(BaseModel):
    outcome: Literal["win", "loss", "draw"]
    prizes_taken: int = Field(default=0, ge=0, le=6)
    evolutions_played: int = Field(default=0, ge=0, le=30)
    kos_scored: int = Field(default=0, ge=0, le=10)

PokemonEmblemRarity = Literal["bronze", "silver", "gold", "master_ball"]


class PokemonMatchEvaluationRequest(BaseModel):
    outcome: Literal["win", "loss", "draw"]
    match_format: Literal["standard", "pocket"] = "standard"
    turns_taken: int = Field(default=6, ge=1, le=200)
    prizes_taken: int = Field(default=6, ge=0, le=6)
    opponent_prizes_taken: int = Field(default=2, ge=0, le=6)
    kos_scored: int = Field(default=3, ge=0, le=10)
    ex_pokemon_koed: int = Field(default=0, ge=0, le=6)
    evolutions_played: int = Field(default=1, ge=0, le=30)
    supporters_played: int = Field(default=1, ge=0, le=30)
    max_single_attack_damage: int = Field(default=120, ge=0, le=2000)
    weakness_exploited: bool = False


class PokemonScoreItem(BaseModel):
    label: str
    points: int


class PokemonPodReward(BaseModel):
    pod_index: int
    reward_type: Literal["crystals", "trade_credits", "pack_hourglasses"]
    amount: int
    label: str


class PokemonEmblemStatus(BaseModel):
    emblem_id: str
    name: str
    description: str
    rarity: PokemonEmblemRarity
    reward_crystals: int
    granted_title: str
    unlocked: bool = False


class EquipPokemonTitleRequest(BaseModel):
    title: str = Field(min_length=1, max_length=80)


class PokemonEmblemOverview(BaseModel):
    equipped_title: str = "Rookie Trainer"
    unlocked_titles: list[str] = Field(default_factory=list)
    total_unlocked: int = 0
    total_emblems: int = 0
    emblems: list[PokemonEmblemStatus] = Field(default_factory=list)


class PokemonMatchEvaluationResponse(BaseModel):
    total_score: int
    reward_pods_earned: int
    breakdown: list[PokemonScoreItem]
    rewards: list[PokemonPodReward]
    newly_unlocked_emblems: list[PokemonEmblemStatus]
    match_progress: dict

PokemonMatchFormat = Literal["standard", "pocket"]
PokemonQueueMode = Literal["casual", "ranked"]
SoloTrialDifficulty = Literal["beginner", "intermediate", "expert", "master"]
PokemonLeagueTier = Literal[
    "Quick League",
    "Poké League",
    "Great League",
    "Ultra League",
    "Master League",
    "Arceus League",
]


class PokemonRankedProfile(BaseModel):
    league: PokemonLeagueTier = "Quick League"
    league_points: int = 0
    mmr: int = 1000
    season_wins: int = 0
    season_losses: int = 0
    ranked_win_streak: int = 0
    reached_arceus: bool = False


class PokemonMatchmakingRequest(BaseModel):
    mode: PokemonQueueMode = "casual"
    match_format: PokemonMatchFormat = "standard"
    deck_id: str = Field(default="pkm-starter-1", min_length=1)


class PokemonSoloTrialRequest(BaseModel):
    trainer_boss_id: str = Field(min_length=1)
    difficulty: SoloTrialDifficulty = "beginner"
    match_format: PokemonMatchFormat = "pocket"
    deck_id: str = Field(default="pkm-starter-1", min_length=1)


class PokemonMatchRoom(BaseModel):
    room_id: str
    mode: Literal["casual", "ranked", "solo_trial"]
    match_format: PokemonMatchFormat
    prize_target: int
    player1_id: str
    player2_id: str
    is_ai_match: bool = False
    trial_difficulty: SoloTrialDifficulty | None = None
    status: Literal["active", "completed"] = "active"
    winner_id: str | None = None


class PokemonQueueResponse(BaseModel):
    status: Literal["searching", "matched"]
    queue_ticket_id: str | None = None
    room: PokemonMatchRoom | None = None


class CompletePokemonRoomRequest(BaseModel):
    winner_user_id: str | None = None
    turns_taken: int = Field(default=6, ge=1, le=200)
    winner_prizes_taken: int = Field(default=6, ge=0, le=6)
    loser_prizes_taken: int = Field(default=2, ge=0, le=6)
    ex_pokemon_koed: int = Field(default=1, ge=0, le=6)
    evolutions_played: int = Field(default=2, ge=0, le=30)
    supporters_played: int = Field(default=2, ge=0, le=30)
    max_single_attack_damage: int = Field(default=180, ge=0, le=2000)
    weakness_exploited: bool = False

PokemonCardRarity = Literal["C", "U", "R", "EX", "SIR"]
PokemonCardCategory = Literal["basic_pokemon", "evolution_pokemon", "trainer", "basic_energy"]


class PokemonExpansionSummary(BaseModel):
    expansion_id: str
    name: str
    pack_cost_crystals: int = 100
    pack_cost_hourglasses: int = 12
    cards_per_pack: int = 5
    featured_cards: list[str]


class OpenPokemonPacksRequest(BaseModel):
    expansion_id: str = Field(min_length=1)
    packs_count: int = Field(default=1, ge=1, le=10)
    payment_method: Literal["crystals", "pack_hourglasses"] = "crystals"


class OpenPokemonPacksResponse(BaseModel):
    expansion_id: str
    packs_opened: int
    payment_method: str
    amount_spent: int
    pulled_cards: list[dict]
    auto_converted_credits: int
    wallet: PokemonWallet


class CraftPokemonCardRequest(BaseModel):
    card_id: str = Field(min_length=1)
    copies: int = Field(default=1, ge=1, le=4)


class WonderPickBoard(BaseModel):
    board_id: str
    trainer_alias: str
    hourglass_cost: int
    candidate_cards: list[dict]


class WonderPickExecuteRequest(BaseModel):
    board_id: str = Field(min_length=1)
    chosen_slot: int = Field(default=0, ge=0, le=4)


class PokemonDeckSaveRequest(BaseModel):
    deck_id: str = Field(min_length=1, max_length=60)
    name: str = Field(min_length=1, max_length=80)
    match_format: PokemonMatchFormat = "pocket"
    card_ids: list[str] = Field(min_length=1)


class PokemonDeckRecord(BaseModel):
    deck_id: str
    name: str
    match_format: PokemonMatchFormat
    card_ids: list[str]
    card_count: int
    basic_pokemon_count: int


class PokemonCollectionOverview(BaseModel):
    total_unique_cards: int
    total_copies: int
    max_deck_slots: int
    cards: dict[str, int]
    decks: list[PokemonDeckRecord]