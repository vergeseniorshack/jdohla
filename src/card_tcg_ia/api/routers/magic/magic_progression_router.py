# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
﻿from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from card_tcg_ia.api.routers.auth_router import get_current_user
from card_tcg_ia.api.routers.social_router import get_social_service
from card_tcg_ia.auth.models import UserPublicProfile
from card_tcg_ia.progression.magic.magic_assessment import MagicAssessmentAndAchievementEngine
from card_tcg_ia.progression.magic.magic_models import (
    EquipMagicTitleRequest,
    MagicAchievementOverview,
    MagicFeatureKey,
    MagicMatchEvaluationRequest,
    MagicMatchEvaluationResponse,
    MagicMatchProgressRequest,
    MagicPlaneswalkerOverview,
    SelectPlaneswalkerRequest,
)
from card_tcg_ia.progression.magic.magic_service import MagicProgressionService
from card_tcg_ia.social.service import SocialPlatformService

router = APIRouter(
    prefix="/api/v1/progression/magic",
    tags=["Magic: The Gathering (MTG Arena) Sanctum, Win Wheel & Achievements"],
)
MAGIC_PROGRESSION_SERVICE = MagicProgressionService()
MAGIC_ASSESSMENT_ENGINE = MagicAssessmentAndAchievementEngine(MAGIC_PROGRESSION_SERVICE)


def get_magic_progression_service() -> MagicProgressionService:
    return MAGIC_PROGRESSION_SERVICE


def get_magic_assessment_engine() -> MagicAssessmentAndAchievementEngine:
    return MAGIC_ASSESSMENT_ENGINE


@router.get("/sanctum", response_model=MagicPlaneswalkerOverview)
def get_magic_planeswalker_sanctum(
    current_user: UserPublicProfile = Depends(get_current_user),
    mtg: MagicProgressionService = Depends(get_magic_progression_service),
) -> MagicPlaneswalkerOverview:
    return mtg.get_overview(current_user.user_id)


@router.post("/avatars/select", response_model=MagicPlaneswalkerOverview)
def select_magic_planeswalker_avatar(
    payload: SelectPlaneswalkerRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    mtg: MagicProgressionService = Depends(get_magic_progression_service),
) -> MagicPlaneswalkerOverview:
    try:
        return mtg.select_planeswalker(current_user.user_id, payload.avatar_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.post("/set-mastery/unlock", response_model=MagicPlaneswalkerOverview)
def unlock_magic_set_mastery_pass(
    current_user: UserPublicProfile = Depends(get_current_user),
    mtg: MagicProgressionService = Depends(get_magic_progression_service),
) -> MagicPlaneswalkerOverview:
    try:
        return mtg.unlock_mastery_pass(current_user.user_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/quests/{quest_id}/reroll", response_model=MagicPlaneswalkerOverview)
def reroll_magic_daily_quest(
    quest_id: str,
    current_user: UserPublicProfile = Depends(get_current_user),
    mtg: MagicProgressionService = Depends(get_magic_progression_service),
) -> MagicPlaneswalkerOverview:
    try:
        return mtg.reroll_quest(current_user.user_id, quest_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/quests/{quest_id}/claim")
def claim_magic_daily_quest(
    quest_id: str,
    current_user: UserPublicProfile = Depends(get_current_user),
    mtg: MagicProgressionService = Depends(get_magic_progression_service),
) -> dict:
    try:
        return mtg.claim_quest_reward(current_user.user_id, quest_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/match-progress")
def record_magic_match_progress(
    payload: MagicMatchProgressRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    mtg: MagicProgressionService = Depends(get_magic_progression_service),
    social: SocialPlatformService = Depends(get_social_service),
) -> dict:
    res = mtg.record_match_progress(
        current_user.user_id,
        outcome=payload.outcome,
        spells_cast=payload.spells_cast,
        lands_played=payload.lands_played,
        creatures_attacked=payload.creatures_attacked,
    )
    if res["levels_gained"] > 0:
        new_lvl = res["overview"]["spark_level"]
        unlocks = res["newly_unlocked_avatars"] + res["newly_unlocked_features"]
        msg = f"¡Tu Chispa de Planeswalker ascendió al Nivel {new_lvl}!"
        if unlocks:
            msg += f" Desbloqueaste: {', '.join(unlocks)}."
        social.push_notification(
            recipient_user_id=current_user.user_id,
            kind="system",
            title=f"Planeswalker Nivel {new_lvl}",
            message=msg,
        )
    return res


@router.post("/match-evaluation", response_model=MagicMatchEvaluationResponse)
def evaluate_magic_match(
    payload: MagicMatchEvaluationRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    engine: MagicAssessmentAndAchievementEngine = Depends(get_magic_assessment_engine),
    social: SocialPlatformService = Depends(get_social_service),
) -> MagicMatchEvaluationResponse:
    res = engine.evaluate_match(current_user.user_id, payload)
    for ach in res.newly_unlocked_achievements:
        social.push_notification(
            recipient_user_id=current_user.user_id,
            kind="system",
            title=f"¡Logro MTG Arena: {ach.name}!",
            message=f"Ganaste +{ach.reward_gold} Oro y el título '{ach.granted_title}'.",
            reference_id=ach.achievement_id,
        )
    return res


@router.get("/achievements", response_model=MagicAchievementOverview)
def list_magic_achievements_and_titles(
    current_user: UserPublicProfile = Depends(get_current_user),
    engine: MagicAssessmentAndAchievementEngine = Depends(get_magic_assessment_engine),
) -> MagicAchievementOverview:
    return engine.get_achievements(current_user.user_id)


@router.post("/titles/equip", response_model=MagicAchievementOverview)
def equip_magic_planeswalker_title(
    payload: EquipMagicTitleRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    engine: MagicAssessmentAndAchievementEngine = Depends(get_magic_assessment_engine),
) -> MagicAchievementOverview:
    try:
        return engine.equip_title(current_user.user_id, payload.title)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/daily-wheel/reset")
def reset_magic_daily_wheel(
    current_user: UserPublicProfile = Depends(get_current_user),
    engine: MagicAssessmentAndAchievementEngine = Depends(get_magic_assessment_engine),
) -> dict:
    return engine.reset_daily_win_wheel(current_user.user_id)


@router.get("/features/{feature_key}")
def check_magic_feature_access(
    feature_key: MagicFeatureKey,
    current_user: UserPublicProfile = Depends(get_current_user),
    mtg: MagicProgressionService = Depends(get_magic_progression_service),
) -> dict:
    return {
        "feature": feature_key,
        "unlocked": mtg.is_feature_unlocked(current_user.user_id, feature_key),
    }