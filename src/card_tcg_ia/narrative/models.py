from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field

SupportedNarrativeTcg = Literal["duel_monsters", "magic", "pokemon"]

ProgressStatus = Literal[
    "IN_PROGRESS",
    "READY_FOR_LEVEL_UP",
    "XP_CAPPED_GATE_LOCKED",
    "READY_FOR_RANK_UP",
    "MAX_LEVEL_REACHED",
]

AvatarExpression = Literal[
    "neutral",
    "confident",
    "thinking",
    "critical_hit",
    "defeat",
]

DialogueTriggerType = Literal[
    "first_unlock",
    "lobby_greeting",
    "lobby_idle_poke",
    "rank_up_congrats",
    "match_start",
    "mirror_or_rival_intro",
    "first_damage_dealt",
    "critical_low_life",
    "signature_card_played",
    "turn_thinking_hint",
    "victory",
    "defeat",
    "concede_reaction",
]

MAX_PLAYER_LEVEL = 30

# Nivel actual L -> Tomos requeridos para pasar a L + 1 (ruptura de rango)
GATE_TOMES_BY_SOURCE_LEVEL: dict[int, int] = {
    4: 1,   # Ascenso a Nivel 5  (Cierre Cap. I)
    9: 3,   # Ascenso a Nivel 10 (Cierre Cap. II)
    14: 5,  # Ascenso a Nivel 15 (Cierre Cap. III)
    19: 8,  # Ascenso a Nivel 20 (Cierre Cap. IV)
    24: 12, # Ascenso a Nivel 25 (Cierre Cap. V)
    29: 20, # Ascenso a Nivel 30 (Rango Máximo / Trono Mítico)
}

TOME_DISPLAY_NAME_BY_TCG: dict[str, str] = {
    "duel_monsters": "Códices del Milenio",
    "magic": "Grimorios Planares",
    "pokemon": "Manuales de Liga",
}


class RankTierDefinition(BaseModel):
    rank_id: str
    tcg_id: SupportedNarrativeTcg
    tier_order: int = Field(ge=0, le=6)
    min_level: int = Field(ge=0, le=MAX_PLAYER_LEVEL)
    max_level: int = Field(ge=0, le=MAX_PLAYER_LEVEL)
    display_name: str
    frame_reward_id: str


RANK_LADDER_BY_TCG: dict[str, list[RankTierDefinition]] = {
    "duel_monsters": [
        RankTierDefinition(rank_id="dm_novice", tcg_id="duel_monsters", tier_order=0, min_level=0, max_level=0, display_name="Duelista Novato", frame_reward_id="frame_dm_novice"),
        RankTierDefinition(rank_id="dm_bronze", tcg_id="duel_monsters", tier_order=1, min_level=1, max_level=5, display_name="Duelista Bronce", frame_reward_id="frame_dm_bronze"),
        RankTierDefinition(rank_id="dm_silver", tcg_id="duel_monsters", tier_order=2, min_level=6, max_level=10, display_name="Duelista Plata", frame_reward_id="frame_dm_silver"),
        RankTierDefinition(rank_id="dm_gold", tcg_id="duel_monsters", tier_order=3, min_level=11, max_level=15, display_name="Duelista Oro", frame_reward_id="frame_dm_gold"),
        RankTierDefinition(rank_id="dm_platinum", tcg_id="duel_monsters", tier_order=4, min_level=16, max_level=20, display_name="Duelista Platino", frame_reward_id="frame_dm_platinum"),
        RankTierDefinition(rank_id="dm_diamond", tcg_id="duel_monsters", tier_order=5, min_level=21, max_level=25, display_name="Duelista Diamante", frame_reward_id="frame_dm_diamond"),
        RankTierDefinition(rank_id="dm_king_of_duels", tcg_id="duel_monsters", tier_order=6, min_level=26, max_level=30, display_name="Rey de los Duelos", frame_reward_id="frame_dm_king"),
    ],
    "magic": [
        RankTierDefinition(rank_id="mtg_latent_spark", tcg_id="magic", tier_order=0, min_level=0, max_level=0, display_name="Chispa Latente", frame_reward_id="frame_mtg_spark"),
        RankTierDefinition(rank_id="mtg_apprentice", tcg_id="magic", tier_order=1, min_level=1, max_level=5, display_name="Aprendiz Arcano", frame_reward_id="frame_mtg_apprentice"),
        RankTierDefinition(rank_id="mtg_conjurer", tcg_id="magic", tier_order=2, min_level=6, max_level=10, display_name="Conjurador", frame_reward_id="frame_mtg_conjurer"),
        RankTierDefinition(rank_id="mtg_plane_walker", tcg_id="magic", tier_order=3, min_level=11, max_level=15, display_name="Caminante Planar", frame_reward_id="frame_mtg_walker"),
        RankTierDefinition(rank_id="mtg_archmage", tcg_id="magic", tier_order=4, min_level=16, max_level=20, display_name="Archimagus", frame_reward_id="frame_mtg_archmage"),
        RankTierDefinition(rank_id="mtg_plane_lord", tcg_id="magic", tier_order=5, min_level=21, max_level=25, display_name="Señor de Planos", frame_reward_id="frame_mtg_lord"),
        RankTierDefinition(rank_id="mtg_mythic_planeswalker", tcg_id="magic", tier_order=6, min_level=26, max_level=30, display_name="Planeswalker Mítico", frame_reward_id="frame_mtg_mythic"),
    ],
    "pokemon": [
        RankTierDefinition(rank_id="pkm_route_one", tcg_id="pokemon", tier_order=0, min_level=0, max_level=0, display_name="Entrenador Ruta 1", frame_reward_id="frame_pkm_route1"),
        RankTierDefinition(rank_id="pkm_local_challenger", tcg_id="pokemon", tier_order=1, min_level=1, max_level=5, display_name="Retador Local", frame_reward_id="frame_pkm_local"),
        RankTierDefinition(rank_id="pkm_gym_aspirant", tcg_id="pokemon", tier_order=2, min_level=6, max_level=10, display_name="Aspirante de Gimnasio", frame_reward_id="frame_pkm_gym"),
        RankTierDefinition(rank_id="pkm_regional_leader", tcg_id="pokemon", tier_order=3, min_level=11, max_level=15, display_name="Líder Regional", frame_reward_id="frame_pkm_regional"),
        RankTierDefinition(rank_id="pkm_elite_four", tcg_id="pokemon", tier_order=4, min_level=16, max_level=20, display_name="Alto Mando", frame_reward_id="frame_pkm_elite"),
        RankTierDefinition(rank_id="pkm_master", tcg_id="pokemon", tier_order=5, min_level=21, max_level=25, display_name="Maestro de Liga", frame_reward_id="frame_pkm_master"),
        RankTierDefinition(rank_id="pkm_world_champion", tcg_id="pokemon", tier_order=6, min_level=26, max_level=30, display_name="Campeón Mundial", frame_reward_id="frame_pkm_champion"),
    ],
}


def xp_required_for_next_level(current_level: int) -> int:
    """XP requerida para avanzar de `current_level` a `current_level + 1`."""
    if current_level < 0:
        raise ValueError("current_level no puede ser negativo.")
    if current_level >= MAX_PLAYER_LEVEL:
        return 0
    step = current_level + 1
    return (100 * (step**2)) + (150 * step)


def tomes_required_for_next_level(current_level: int) -> int:
    """Tomos de maestría requeridos al romper un techo de rango."""
    return GATE_TOMES_BY_SOURCE_LEVEL.get(current_level, 0)


def resolve_rank_for_level(tcg_id: str, level: int) -> RankTierDefinition:
    ladder = RANK_LADDER_BY_TCG.get(tcg_id)
    if not ladder:
        raise ValueError(f"TCG '{tcg_id}' no soportado en progresión narrativa.")
    clamped = max(0, min(level, MAX_PLAYER_LEVEL))
    for tier in ladder:
        if tier.min_level <= clamped <= tier.max_level:
            return tier
    return ladder[-1]


def resolve_next_rank(tcg_id: str, level: int) -> RankTierDefinition | None:
    current = resolve_rank_for_level(tcg_id, level)
    ladder = RANK_LADDER_BY_TCG[tcg_id]
    for tier in ladder:
        if tier.tier_order == current.tier_order + 1:
            return tier
    return None


class TcgLevelProgressView(BaseModel):
    user_id: str
    tcg_id: SupportedNarrativeTcg
    current_level: int = Field(ge=0, le=MAX_PLAYER_LEVEL)
    max_level: int = MAX_PLAYER_LEVEL
    current_rank_id: str
    current_rank_name: str
    next_rank_id: str | None = None
    next_rank_name: str | None = None
    xp_in_current_level: int = Field(ge=0)
    xp_required_for_next_level: int = Field(ge=0)
    progress_percent: float = Field(ge=0.0, le=100.0)
    total_xp_earned: int = Field(ge=0)
    tomes_balance: int = Field(ge=0)
    tomes_display_name: str
    tomes_required_for_next_level: int = Field(ge=0)
    is_gate_level: bool
    pending_gate_missions: list[str] = Field(default_factory=list)
    status: ProgressStatus
    active_companion_character_id: str | None = None


class AvatarCosmeticItem(BaseModel):
    cosmetic_id: str
    tcg_id: SupportedNarrativeTcg
    layer: Literal[
        "base_silhouette",
        "outfit_id",
        "frame_id",
        "companion_or_relic_id",
        "title_badge_id",
    ]
    display_name: str
    required_level: int = Field(ge=0, le=MAX_PLAYER_LEVEL)
    description: str


class PlayerAvatarConfig(BaseModel):
    user_id: str
    tcg_id: SupportedNarrativeTcg
    base_silhouette: str
    expression: AvatarExpression = "neutral"
    outfit_id: str
    frame_id: str
    companion_or_relic_id: str
    title_badge_id: str
    unlocked_cosmetics: list[str] = Field(default_factory=list)


class DialogueLine(BaseModel):
    line_id: str
    trigger_type: DialogueTriggerType
    text: str
    emotion: AvatarExpression = "neutral"
    min_player_level: int = 0
    rival_character_id: str | None = None


class CharacterDefinition(BaseModel):
    character_id: str
    tcg_id: SupportedNarrativeTcg
    display_name: str
    title: str
    narrative_role: Literal[
        "initial_guide",
        "first_rival",
        "tactical_strategist",
        "act_two_antagonist",
        "elite_mentor",
        "mythic_sovereign",
    ]
    unlock_level: int = Field(ge=0, le=MAX_PLAYER_LEVEL)
    archetype_summary: str
    signature_card_name: str
    ai_persona_style: str
    dialogues: list[DialogueLine] = Field(default_factory=list)


class LevelMissionDefinition(BaseModel):
    mission_id: str
    tcg_id: SupportedNarrativeTcg
    chapter_number: int = Field(ge=1, le=6)
    required_level: int = Field(ge=0, le=MAX_PLAYER_LEVEL)
    gate_for_source_level: int | None = None
    title: str
    description: str
    event_key: str
    target_count: int = Field(gt=0)
    xp_reward: int = Field(ge=0)
    tomes_reward: int = Field(ge=0, default=0)
    cosmetic_reward_id: str | None = None


class StoryChapterDefinition(BaseModel):
    chapter_id: str
    tcg_id: SupportedNarrativeTcg
    chapter_number: int = Field(ge=1, le=6)
    title: str
    min_level: int = Field(ge=0, le=MAX_PLAYER_LEVEL)
    max_level: int = Field(ge=0, le=MAX_PLAYER_LEVEL)
    synopsis: str
    featured_character_id: str
    boss_character_id: str
    gate_source_level: int
    tomes_to_break_gate: int = Field(ge=0)
    completion_title_badge_id: str


def build_progress_view(
    *,
    user_id: str,
    tcg_id: SupportedNarrativeTcg,
    current_level: int,
    xp_in_current_level: int,
    total_xp_earned: int,
    tomes_balance: int,
    pending_gate_missions: list[str],
    active_companion_character_id: str | None = None,
) -> TcgLevelProgressView:
    """Calcula la barra de progreso exacta, el estado de bloqueo por Tomos/Misiones y el siguiente rango."""
    rank = resolve_rank_for_level(tcg_id, current_level)
    next_rank = resolve_next_rank(tcg_id, current_level)

    if current_level >= MAX_PLAYER_LEVEL:
        return TcgLevelProgressView(
            user_id=user_id,
            tcg_id=tcg_id,
            current_level=MAX_PLAYER_LEVEL,
            current_rank_id=rank.rank_id,
            current_rank_name=rank.display_name,
            next_rank_id=None,
            next_rank_name=None,
            xp_in_current_level=0,
            xp_required_for_next_level=0,
            progress_percent=100.0,
            total_xp_earned=total_xp_earned,
            tomes_balance=tomes_balance,
            tomes_display_name=TOME_DISPLAY_NAME_BY_TCG[tcg_id],
            tomes_required_for_next_level=0,
            is_gate_level=False,
            pending_gate_missions=[],
            status="MAX_LEVEL_REACHED",
            active_companion_character_id=active_companion_character_id,
        )

    xp_req = xp_required_for_next_level(current_level)
    tomes_req = tomes_required_for_next_level(current_level)
    is_gate = tomes_req > 0 or len(pending_gate_missions) > 0
    capped_xp = min(xp_in_current_level, xp_req)
    pct = round((capped_xp / xp_req) * 100.0, 2) if xp_req > 0 else 100.0

    if capped_xp < xp_req:
        status: ProgressStatus = "IN_PROGRESS"
    elif is_gate:
        if pending_gate_missions or tomes_balance < tomes_req:
            status = "XP_CAPPED_GATE_LOCKED"
        else:
            status = "READY_FOR_RANK_UP"
    else:
        status = "READY_FOR_LEVEL_UP"

    return TcgLevelProgressView(
        user_id=user_id,
        tcg_id=tcg_id,
        current_level=current_level,
        current_rank_id=rank.rank_id,
        current_rank_name=rank.display_name,
        next_rank_id=next_rank.rank_id if next_rank else None,
        next_rank_name=next_rank.display_name if next_rank else None,
        xp_in_current_level=capped_xp,
        xp_required_for_next_level=xp_req,
        progress_percent=pct,
        total_xp_earned=total_xp_earned,
        tomes_balance=tomes_balance,
        tomes_display_name=TOME_DISPLAY_NAME_BY_TCG[tcg_id],
        tomes_required_for_next_level=tomes_req,
        is_gate_level=is_gate,
        pending_gate_missions=list(pending_gate_missions),
        status=status,
        active_companion_character_id=active_companion_character_id,
    )