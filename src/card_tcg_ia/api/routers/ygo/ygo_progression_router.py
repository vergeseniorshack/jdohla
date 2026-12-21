# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
﻿from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from card_tcg_ia.api.routers.auth_router import get_current_user
from card_tcg_ia.api.routers.social_router import get_social_service
from card_tcg_ia.auth.models import UserPublicProfile
from card_tcg_ia.progression.ygo.models import (
    DuelAssessmentRequest,
    DuelAssessmentResponse,
    DuelProgressEventRequest,
    EquipSkillRequest,
    EquipTitleRequest,
    SelectCharacterRequest,
    YgoFeatureKey,
    YgoTrophyOverview,
    YgoWorldOverview,
)
from card_tcg_ia.progression.ygo.ygo_assessment import YgoAssessmentAndTrophyEngine
from card_tcg_ia.progression.ygo.ygo_service import YgoProgressionService
from card_tcg_ia.social.service import SocialPlatformService

router = APIRouter(
    prefix="/api/v1/progression/duel_monsters",
    tags=["Yu-Gi-Oh! Duel World, Stages, Assessment & Trophies"],
)
YGO_PROGRESSION_SERVICE = YgoProgressionService()
YGO_ASSESSMENT_ENGINE = YgoAssessmentAndTrophyEngine(YGO_PROGRESSION_SERVICE)


def get_ygo_progression_service() -> YgoProgressionService:
    return YGO_PROGRESSION_SERVICE


def get_ygo_assessment_engine() -> YgoAssessmentAndTrophyEngine:
    return YGO_ASSESSMENT_ENGINE


@router.get("/world", response_model=YgoWorldOverview)
def get_ygo_world_state(
    current_user: UserPublicProfile = Depends(get_current_user),
    ygo: YgoProgressionService = Depends(get_ygo_progression_service),
) -> YgoWorldOverview:
    return ygo.get_world_overview(current_user.user_id)


@router.post("/characters/select", response_model=YgoWorldOverview)
def select_active_ygo_character(
    payload: SelectCharacterRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    ygo: YgoProgressionService = Depends(get_ygo_progression_service),
) -> YgoWorldOverview:
    try:
        return ygo.select_character(current_user.user_id, payload.character_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.post("/characters/equip-skill", response_model=YgoWorldOverview)
def equip_ygo_character_skill(
    payload: EquipSkillRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    ygo: YgoProgressionService = Depends(get_ygo_progression_service),
) -> YgoWorldOverview:
    try:
        return ygo.equip_skill(current_user.user_id, payload.character_id, payload.skill_name)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/missions/{mission_id}/claim")
def claim_ygo_stage_mission(
    mission_id: str,
    current_user: UserPublicProfile = Depends(get_current_user),
    ygo: YgoProgressionService = Depends(get_ygo_progression_service),
) -> dict:
    try:
        return ygo.claim_mission_reward(current_user.user_id, mission_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/stage/advance")
def advance_ygo_world_stage(
    current_user: UserPublicProfile = Depends(get_current_user),
    ygo: YgoProgressionService = Depends(get_ygo_progression_service),
    social: SocialPlatformService = Depends(get_social_service),
) -> dict:
    try:
        result = ygo.advance_stage(current_user.user_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    unlock_summary = ", ".join(
        result["newly_unlocked_characters"] + result["newly_unlocked_features"]
    )
    msg = f"¡Subiste a la Fase {result['new_stage']} en Duel World (DM)!"
    if unlock_summary:
        msg += f" Desbloqueaste: {unlock_summary}."
    social.push_notification(
        recipient_user_id=current_user.user_id,
        kind="system",
        title=f"Duel World Fase {result['new_stage']}",
        message=msg,
    )
    return result


@router.post("/duel-progress")
def register_ygo_duel_progress(
    payload: DuelProgressEventRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    ygo: YgoProgressionService = Depends(get_ygo_progression_service),
    social: SocialPlatformService = Depends(get_social_service),
) -> dict:
    try:
        result = ygo.record_duel_progress(
            current_user.user_id,
            outcome=payload.outcome,
            cards_played=payload.cards_played,
            is_gate_duel=payload.is_gate_duel,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if result["unlocked_skills"]:
        social.push_notification(
            recipient_user_id=current_user.user_id,
            kind="system",
            title="Nueva Habilidad Desbloqueada",
            message=f"Obtuviste la habilidad: {', '.join(result['unlocked_skills'])}.",
        )
    return result


@router.post("/duel-assessment", response_model=DuelAssessmentResponse)
def evaluate_ygo_duel_assessment(
    payload: DuelAssessmentRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    engine: YgoAssessmentAndTrophyEngine = Depends(get_ygo_assessment_engine),
    social: SocialPlatformService = Depends(get_social_service),
) -> DuelAssessmentResponse:
    try:
        res = engine.evaluate_duel(current_user.user_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    for trophy in res.newly_unlocked_trophies:
        social.push_notification(
            recipient_user_id=current_user.user_id,
            kind="system",
            title=f"¡Trofeo Desbloqueado: {trophy.name}!",
            message=f"Ganaste +{trophy.reward_gems} Gemas y el título '{trophy.granted_title}'.",
            reference_id=trophy.trophy_id,
        )
    return res


@router.get("/trophies", response_model=YgoTrophyOverview)
def list_ygo_trophies_and_titles(
    current_user: UserPublicProfile = Depends(get_current_user),
    engine: YgoAssessmentAndTrophyEngine = Depends(get_ygo_assessment_engine),
) -> YgoTrophyOverview:
    return engine.get_trophies(current_user.user_id)


@router.post("/titles/equip", response_model=YgoTrophyOverview)
def equip_ygo_player_title(
    payload: EquipTitleRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    engine: YgoAssessmentAndTrophyEngine = Depends(get_ygo_assessment_engine),
) -> YgoTrophyOverview:
    try:
        return engine.equip_title(current_user.user_id, payload.title)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/features/{feature_key}")
def check_ygo_feature_access(
    feature_key: YgoFeatureKey,
    current_user: UserPublicProfile = Depends(get_current_user),
    ygo: YgoProgressionService = Depends(get_ygo_progression_service),
) -> dict:
    unlocked = ygo.is_feature_unlocked(current_user.user_id, feature_key)
    return {"feature": feature_key, "unlocked": unlocked}