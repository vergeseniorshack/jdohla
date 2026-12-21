from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from card_tcg_ia.api.routers.auth_router import get_current_user
from card_tcg_ia.api.routers.social_router import get_social_service
from card_tcg_ia.auth.models import UserPublicProfile
from card_tcg_ia.progression.pokemon.pokemon_assessment import PokemonAssessmentAndEmblemEngine
from card_tcg_ia.progression.pokemon.pokemon_models import (
    EquipPokemonTitleRequest,
    PokemonEmblemOverview,
    PokemonFeatureKey,
    PokemonMatchEvaluationRequest,
    PokemonMatchEvaluationResponse,
    PokemonMatchProgressRequest,
    PokemonTrainerOverview,
    SelectPartnerRequest,
)
from card_tcg_ia.progression.pokemon.pokemon_service import PokemonProgressionService
from card_tcg_ia.social.service import SocialPlatformService

router = APIRouter(
    prefix="/api/v1/progression/pokemon",
    tags=["Pokémon TCG Trainer Hub, Battle Pass, Evaluation & Emblems"],
)
POKEMON_PROGRESSION_SERVICE = PokemonProgressionService()
POKEMON_ASSESSMENT_ENGINE = PokemonAssessmentAndEmblemEngine(POKEMON_PROGRESSION_SERVICE)


def get_pokemon_progression_service() -> PokemonProgressionService:
    return POKEMON_PROGRESSION_SERVICE


def get_pokemon_assessment_engine() -> PokemonAssessmentAndEmblemEngine:
    return POKEMON_ASSESSMENT_ENGINE


@router.get("/hub", response_model=PokemonTrainerOverview)
def get_pokemon_trainer_hub(
    current_user: UserPublicProfile = Depends(get_current_user),
    pkm: PokemonProgressionService = Depends(get_pokemon_progression_service),
) -> PokemonTrainerOverview:
    return pkm.get_trainer_overview(current_user.user_id)


@router.post("/partners/select", response_model=PokemonTrainerOverview)
def select_pokemon_partner(
    payload: SelectPartnerRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    pkm: PokemonProgressionService = Depends(get_pokemon_progression_service),
) -> PokemonTrainerOverview:
    try:
        return pkm.select_partner(current_user.user_id, payload.partner_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.post("/battle-pass/upgrade", response_model=PokemonTrainerOverview)
def upgrade_pokemon_battle_pass(
    current_user: UserPublicProfile = Depends(get_current_user),
    pkm: PokemonProgressionService = Depends(get_pokemon_progression_service),
) -> PokemonTrainerOverview:
    try:
        return pkm.upgrade_premium_battle_pass(current_user.user_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/quests/{quest_id}/claim")
def claim_pokemon_quest(
    quest_id: str,
    current_user: UserPublicProfile = Depends(get_current_user),
    pkm: PokemonProgressionService = Depends(get_pokemon_progression_service),
) -> dict:
    try:
        return pkm.claim_quest_reward(current_user.user_id, quest_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/match-progress")
def record_pokemon_match_progress(
    payload: PokemonMatchProgressRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    pkm: PokemonProgressionService = Depends(get_pokemon_progression_service),
    social: SocialPlatformService = Depends(get_social_service),
) -> dict:
    res = pkm.record_match_progress(
        current_user.user_id,
        outcome=payload.outcome,
        prizes_taken=payload.prizes_taken,
        evolutions_played=payload.evolutions_played,
        kos_scored=payload.kos_scored,
    )
    if res["levels_gained"] > 0:
        new_lvl = res["overview"]["trainer_level"]
        unlocks = res["newly_unlocked_partners"] + res["newly_unlocked_features"]
        msg = f"¡Alcanzaste el Nivel de Entrenador {new_lvl} en Pokémon TCG!"
        if unlocks:
            msg += f" Desbloqueaste: {', '.join(unlocks)}."
        social.push_notification(
            recipient_user_id=current_user.user_id,
            kind="system",
            title=f"Entrenador Nivel {new_lvl}",
            message=msg,
        )
    return res


@router.post("/match-evaluation", response_model=PokemonMatchEvaluationResponse)
def evaluate_pokemon_match(
    payload: PokemonMatchEvaluationRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    engine: PokemonAssessmentAndEmblemEngine = Depends(get_pokemon_assessment_engine),
    social: SocialPlatformService = Depends(get_social_service),
) -> PokemonMatchEvaluationResponse:
    res = engine.evaluate_match(current_user.user_id, payload)
    for emb in res.newly_unlocked_emblems:
        social.push_notification(
            recipient_user_id=current_user.user_id,
            kind="system",
            title=f"¡Emblema Pokémon: {emb.name}!",
            message=f"Ganaste +{emb.reward_crystals} Cristales y el título '{emb.granted_title}'.",
            reference_id=emb.emblem_id,
        )
    return res


@router.get("/emblems", response_model=PokemonEmblemOverview)
def list_pokemon_emblems_and_titles(
    current_user: UserPublicProfile = Depends(get_current_user),
    engine: PokemonAssessmentAndEmblemEngine = Depends(get_pokemon_assessment_engine),
) -> PokemonEmblemOverview:
    return engine.get_emblems(current_user.user_id)


@router.post("/titles/equip", response_model=PokemonEmblemOverview)
def equip_pokemon_trainer_title(
    payload: EquipPokemonTitleRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    engine: PokemonAssessmentAndEmblemEngine = Depends(get_pokemon_assessment_engine),
) -> PokemonEmblemOverview:
    try:
        return engine.equip_title(current_user.user_id, payload.title)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/features/{feature_key}")
def check_pokemon_feature_access(
    feature_key: PokemonFeatureKey,
    current_user: UserPublicProfile = Depends(get_current_user),
    pkm: PokemonProgressionService = Depends(get_pokemon_progression_service),
) -> dict:
    return {
        "feature": feature_key,
        "unlocked": pkm.is_feature_unlocked(current_user.user_id, feature_key),
    }