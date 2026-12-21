# free signals: https://194-242-56-10.sslip.io/m/gh
﻿from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from card_tcg_ia.api.routers.auth_router import get_current_user
from card_tcg_ia.api.routers.ygo.ygo_progression_router import YGO_PROGRESSION_SERVICE
from card_tcg_ia.auth.models import UserPublicProfile
from card_tcg_ia.progression.ygo.models import (
    CardTraderBuyRequest,
    CardTraderOffer,
    OpenBoxPacksRequest,
    OpenBoxPacksResponse,
    RedeemTicketRequest,
    YgoBoxSummary,
    YgoCollectionOverview,
    YgoDeckRecord,
    YgoDeckSaveRequest,
)
from card_tcg_ia.progression.ygo.ygo_economy import YgoEconomyAndDeckService

router = APIRouter(
    prefix="/api/v1/economy/duel_monsters",
    tags=["Yu-Gi-Oh! Boxes, Tickets, Card Trader & Deck Builder"],
)

YGO_ECONOMY_SERVICE = YgoEconomyAndDeckService(YGO_PROGRESSION_SERVICE)


def get_ygo_economy_service() -> YgoEconomyAndDeckService:
    return YGO_ECONOMY_SERVICE


@router.get("/boxes", response_model=list[YgoBoxSummary])
def list_ygo_shop_boxes(
    current_user: UserPublicProfile = Depends(get_current_user),
    econ: YgoEconomyAndDeckService = Depends(get_ygo_economy_service),
) -> list[YgoBoxSummary]:
    return econ.list_boxes(current_user.user_id)


@router.post("/boxes/open", response_model=OpenBoxPacksResponse)
def open_ygo_box_packs(
    payload: OpenBoxPacksRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    econ: YgoEconomyAndDeckService = Depends(get_ygo_economy_service),
) -> OpenBoxPacksResponse:
    try:
        return econ.open_box_packs(current_user.user_id, payload)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/boxes/{box_id}/reset", response_model=YgoBoxSummary)
def reset_ygo_shop_box(
    box_id: str,
    current_user: UserPublicProfile = Depends(get_current_user),
    econ: YgoEconomyAndDeckService = Depends(get_ygo_economy_service),
) -> YgoBoxSummary:
    try:
        return econ.reset_box(current_user.user_id, box_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/tickets/redeem")
def redeem_ygo_card_ticket(
    payload: RedeemTicketRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    econ: YgoEconomyAndDeckService = Depends(get_ygo_economy_service),
) -> dict:
    try:
        return econ.redeem_ticket(current_user.user_id, payload)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/card-trader/offers", response_model=list[CardTraderOffer])
def get_ygo_card_trader_offers(
    current_user: UserPublicProfile = Depends(get_current_user),
    econ: YgoEconomyAndDeckService = Depends(get_ygo_economy_service),
) -> list[CardTraderOffer]:
    try:
        return econ.list_card_trader_offers(current_user.user_id)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.post("/card-trader/buy")
def buy_from_ygo_card_trader(
    payload: CardTraderBuyRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    econ: YgoEconomyAndDeckService = Depends(get_ygo_economy_service),
) -> dict:
    try:
        return econ.buy_card_trader_offer(current_user.user_id, payload.offer_id)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/collection", response_model=YgoCollectionOverview)
def get_my_ygo_collection(
    current_user: UserPublicProfile = Depends(get_current_user),
    econ: YgoEconomyAndDeckService = Depends(get_ygo_economy_service),
) -> YgoCollectionOverview:
    return econ.get_collection_overview(current_user.user_id)


@router.post("/decks", response_model=YgoDeckRecord)
def save_my_ygo_deck(
    payload: YgoDeckSaveRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    econ: YgoEconomyAndDeckService = Depends(get_ygo_economy_service),
) -> YgoDeckRecord:
    try:
        return econ.save_deck(current_user.user_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc