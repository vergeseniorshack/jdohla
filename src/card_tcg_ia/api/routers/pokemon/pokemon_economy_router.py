# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
﻿from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from card_tcg_ia.api.routers.auth_router import get_current_user
from card_tcg_ia.api.routers.pokemon.pokemon_progression_router import POKEMON_PROGRESSION_SERVICE
from card_tcg_ia.auth.models import UserPublicProfile
from card_tcg_ia.progression.pokemon.pokemon_economy import PokemonEconomyAndDeckService
from card_tcg_ia.progression.pokemon.pokemon_models import (
    CraftPokemonCardRequest,
    OpenPokemonPacksRequest,
    OpenPokemonPacksResponse,
    PokemonCollectionOverview,
    PokemonDeckRecord,
    PokemonDeckSaveRequest,
    PokemonExpansionSummary,
    WonderPickBoard,
    WonderPickExecuteRequest,
)

router = APIRouter(
    prefix="/api/v1/economy/pokemon",
    tags=["Pokémon TCG Boosters, Crafting, Wonder Pick & Deck Builder"],
)

POKEMON_ECONOMY_SERVICE = PokemonEconomyAndDeckService(POKEMON_PROGRESSION_SERVICE)


def get_pokemon_economy_service() -> PokemonEconomyAndDeckService:
    return POKEMON_ECONOMY_SERVICE


@router.get("/expansions", response_model=list[PokemonExpansionSummary])
def list_pokemon_expansions(
    econ: PokemonEconomyAndDeckService = Depends(get_pokemon_economy_service),
) -> list[PokemonExpansionSummary]:
    return econ.list_expansions()


@router.post("/packs/open", response_model=OpenPokemonPacksResponse)
def open_pokemon_booster_packs(
    payload: OpenPokemonPacksRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    econ: PokemonEconomyAndDeckService = Depends(get_pokemon_economy_service),
) -> OpenPokemonPacksResponse:
    try:
        return econ.open_booster_packs(current_user.user_id, payload)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/craft")
def craft_pokemon_card_with_credits(
    payload: CraftPokemonCardRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    econ: PokemonEconomyAndDeckService = Depends(get_pokemon_economy_service),
) -> dict:
    try:
        return econ.craft_card(current_user.user_id, payload)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/wonder-picks", response_model=list[WonderPickBoard])
def list_pokemon_wonder_pick_boards(
    current_user: UserPublicProfile = Depends(get_current_user),
    econ: PokemonEconomyAndDeckService = Depends(get_pokemon_economy_service),
) -> list[WonderPickBoard]:
    try:
        return econ.list_wonder_picks(current_user.user_id)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.post("/wonder-picks/pick")
def execute_pokemon_wonder_pick(
    payload: WonderPickExecuteRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    econ: PokemonEconomyAndDeckService = Depends(get_pokemon_economy_service),
) -> dict:
    try:
        return econ.execute_wonder_pick(current_user.user_id, payload)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/collection", response_model=PokemonCollectionOverview)
def get_my_pokemon_collection(
    current_user: UserPublicProfile = Depends(get_current_user),
    econ: PokemonEconomyAndDeckService = Depends(get_pokemon_economy_service),
) -> PokemonCollectionOverview:
    return econ.get_collection_overview(current_user.user_id)


@router.post("/decks", response_model=PokemonDeckRecord)
def save_my_pokemon_deck(
    payload: PokemonDeckSaveRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    econ: PokemonEconomyAndDeckService = Depends(get_pokemon_economy_service),
) -> PokemonDeckRecord:
    try:
        return econ.save_deck(current_user.user_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc