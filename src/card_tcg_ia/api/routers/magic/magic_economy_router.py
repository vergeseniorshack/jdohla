# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
﻿from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from card_tcg_ia.api.routers.auth_router import get_current_user
from card_tcg_ia.api.routers.magic.magic_progression_router import MAGIC_PROGRESSION_SERVICE
from card_tcg_ia.auth.models import UserPublicProfile
from card_tcg_ia.progression.magic.magic_economy import MagicEconomyAndDeckService
from card_tcg_ia.progression.magic.magic_models import (
    CraftMagicCardRequest,
    MagicCollectionOverview,
    MagicDeckRecord,
    MagicDeckSaveRequest,
    MagicSetSummary,
    OpenMagicPacksRequest,
    OpenMagicPacksResponse,
)

router = APIRouter(
    prefix="/api/v1/economy/magic",
    tags=["Magic: The Gathering Boosters, Wildcard Wheel, The Vault & Deck Builder"],
)

MAGIC_ECONOMY_SERVICE = MagicEconomyAndDeckService(MAGIC_PROGRESSION_SERVICE)


def get_magic_economy_service() -> MagicEconomyAndDeckService:
    return MAGIC_ECONOMY_SERVICE


@router.get("/sets", response_model=list[MagicSetSummary])
def list_magic_sets(
    econ: MagicEconomyAndDeckService = Depends(get_magic_economy_service),
) -> list[MagicSetSummary]:
    return econ.list_sets()


@router.post("/packs/open", response_model=OpenMagicPacksResponse)
def open_magic_booster_packs(
    payload: OpenMagicPacksRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    econ: MagicEconomyAndDeckService = Depends(get_magic_economy_service),
) -> OpenMagicPacksResponse:
    try:
        return econ.open_packs(current_user.user_id, payload)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/wildcards/craft")
def craft_magic_card_with_wildcard(
    payload: CraftMagicCardRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    econ: MagicEconomyAndDeckService = Depends(get_magic_economy_service),
) -> dict:
    try:
        return econ.craft_with_wildcard(current_user.user_id, payload)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/vault/open")
def open_magic_vault(
    current_user: UserPublicProfile = Depends(get_current_user),
    econ: MagicEconomyAndDeckService = Depends(get_magic_economy_service),
) -> dict:
    try:
        return econ.open_vault(current_user.user_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/collection", response_model=MagicCollectionOverview)
def get_my_magic_collection(
    current_user: UserPublicProfile = Depends(get_current_user),
    econ: MagicEconomyAndDeckService = Depends(get_magic_economy_service),
) -> MagicCollectionOverview:
    return econ.get_collection_overview(current_user.user_id)


@router.post("/decks", response_model=MagicDeckRecord)
def save_my_magic_deck(
    payload: MagicDeckSaveRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    econ: MagicEconomyAndDeckService = Depends(get_magic_economy_service),
) -> MagicDeckRecord:
    try:
        return econ.save_deck(current_user.user_id, payload)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc