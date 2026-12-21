# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
﻿from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from card_tcg_ia.api.routers.auth_router import get_current_user
from card_tcg_ia.api.routers.magic.magic_matchmaking_router import MAGIC_MATCHMAKING_SERVICE
from card_tcg_ia.api.routers.magic.magic_progression_router import MAGIC_PROGRESSION_SERVICE
from card_tcg_ia.api.routers.pokemon.pokemon_matchmaking_router import POKEMON_MATCHMAKING_SERVICE
from card_tcg_ia.api.routers.pokemon.pokemon_progression_router import POKEMON_PROGRESSION_SERVICE
from card_tcg_ia.api.routers.social_router import get_social_service
from card_tcg_ia.api.routers.ygo.ygo_matchmaking_router import YGO_MATCHMAKING_SERVICE
from card_tcg_ia.api.routers.ygo.ygo_progression_router import YGO_PROGRESSION_SERVICE
from card_tcg_ia.auth.models import UserPublicProfile
from card_tcg_ia.progression.multi_tcg_hub import (
    EnterWorldResponse,
    MultiTcgWorldHub,
    SettleWorldMatchRequest,
    SupportedTcgId,
)
from card_tcg_ia.social.service import SocialPlatformService

router = APIRouter(
    prefix="/api/v1/worlds",
    tags=["Multi-TCG Worlds Hub (Duel Links Gateway)"],
)


def get_worlds_hub(
    social: SocialPlatformService = Depends(get_social_service),
) -> MultiTcgWorldHub:
    return MultiTcgWorldHub(
        ygo_service=YGO_PROGRESSION_SERVICE,
        ygo_matchmaking=YGO_MATCHMAKING_SERVICE,
        pokemon_service=POKEMON_PROGRESSION_SERVICE,
        pokemon_matchmaking=POKEMON_MATCHMAKING_SERVICE,
        magic_service=MAGIC_PROGRESSION_SERVICE,
        magic_matchmaking=MAGIC_MATCHMAKING_SERVICE,
        social_service=social,
    )


@router.get("")
def list_available_worlds(
    current_user: UserPublicProfile = Depends(get_current_user),
    hub: MultiTcgWorldHub = Depends(get_worlds_hub),
) -> dict:
    return hub.list_worlds(current_user.user_id)


@router.post("/{tcg_id}/enter", response_model=EnterWorldResponse)
def enter_tcg_world(
    tcg_id: SupportedTcgId,
    current_user: UserPublicProfile = Depends(get_current_user),
    hub: MultiTcgWorldHub = Depends(get_worlds_hub),
) -> EnterWorldResponse:
    try:
        return hub.enter_world(current_user.user_id, tcg_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/{tcg_id}/matches/settle")
def settle_world_match(
    tcg_id: SupportedTcgId,
    payload: SettleWorldMatchRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    hub: MultiTcgWorldHub = Depends(get_worlds_hub),
) -> dict:
    return hub.settle_match(current_user.user_id, tcg_id, payload)