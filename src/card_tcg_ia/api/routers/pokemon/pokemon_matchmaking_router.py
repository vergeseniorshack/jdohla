# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
﻿from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from card_tcg_ia.api.routers.auth_router import get_current_user
from card_tcg_ia.api.routers.pokemon.pokemon_progression_router import (
    POKEMON_ASSESSMENT_ENGINE,
    POKEMON_PROGRESSION_SERVICE,
)
from card_tcg_ia.api.routers.social_router import get_social_service
from card_tcg_ia.auth.models import UserPublicProfile
from card_tcg_ia.progression.pokemon.pokemon_matchmaking import PokemonMatchmakingAndTrialsService
from card_tcg_ia.progression.pokemon.pokemon_models import (
    CompletePokemonRoomRequest,
    PokemonMatchmakingRequest,
    PokemonMatchRoom,
    PokemonQueueResponse,
    PokemonRankedProfile,
    PokemonSoloTrialRequest,
)
from card_tcg_ia.social.service import SocialPlatformService

router = APIRouter(
    prefix="/api/v1/matchmaking/pokemon",
    tags=["Pokémon TCG Matchmaking PvP, Arceus Ranked Ladder & Solo Trials"],
)

POKEMON_MATCHMAKING_SERVICE = PokemonMatchmakingAndTrialsService(
    POKEMON_PROGRESSION_SERVICE,
    POKEMON_ASSESSMENT_ENGINE,
)


def get_pokemon_matchmaking_service() -> PokemonMatchmakingAndTrialsService:
    return POKEMON_MATCHMAKING_SERVICE


@router.get("/ranked", response_model=PokemonRankedProfile)
def get_my_pokemon_ranked_status(
    current_user: UserPublicProfile = Depends(get_current_user),
    mm: PokemonMatchmakingAndTrialsService = Depends(get_pokemon_matchmaking_service),
) -> PokemonRankedProfile:
    return mm.get_ranked_profile(current_user.user_id)


@router.post("/queue", response_model=PokemonQueueResponse)
def enqueue_pokemon_matchmaking(
    payload: PokemonMatchmakingRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    mm: PokemonMatchmakingAndTrialsService = Depends(get_pokemon_matchmaking_service),
    social: SocialPlatformService = Depends(get_social_service),
) -> PokemonQueueResponse:
    try:
        res = mm.enqueue_pvp(current_user.user_id, payload)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    if res.status == "searching":
        social.set_presence(
            current_user.user_id,
            "looking_for_match",
            f"Buscando partida Pokémon {payload.mode}",
        )
    elif res.room is not None:
        social.set_presence(
            res.room.player1_id, "in_duel", f"En partida Pokémon {payload.mode}"
        )
        social.set_presence(
            res.room.player2_id, "in_duel", f"En partida Pokémon {payload.mode}"
        )
    return res


@router.delete("/queue")
def cancel_pokemon_matchmaking_queue(
    current_user: UserPublicProfile = Depends(get_current_user),
    mm: PokemonMatchmakingAndTrialsService = Depends(get_pokemon_matchmaking_service),
    social: SocialPlatformService = Depends(get_social_service),
) -> dict[str, bool]:
    cancelled = mm.cancel_queue(current_user.user_id)
    if cancelled:
        social.set_presence(current_user.user_id, "online", None)
    return {"cancelled": cancelled}


@router.get("/solo-trials")
def list_pokemon_solo_trials(
    current_user: UserPublicProfile = Depends(get_current_user),
    mm: PokemonMatchmakingAndTrialsService = Depends(get_pokemon_matchmaking_service),
) -> list[dict]:
    return mm.list_solo_trials(current_user.user_id)


@router.post("/solo-trials/start", response_model=PokemonMatchRoom)
def start_pokemon_solo_trial(
    payload: PokemonSoloTrialRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    mm: PokemonMatchmakingAndTrialsService = Depends(get_pokemon_matchmaking_service),
    social: SocialPlatformService = Depends(get_social_service),
) -> PokemonMatchRoom:
    try:
        room = mm.start_solo_trial(current_user.user_id, payload)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    social.set_presence(
        current_user.user_id, "in_duel", f"Solo Trial ({payload.difficulty})"
    )
    return room


@router.post("/rooms/{room_id}/complete")
def complete_pokemon_match_room(
    room_id: str,
    payload: CompletePokemonRoomRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    mm: PokemonMatchmakingAndTrialsService = Depends(get_pokemon_matchmaking_service),
    social: SocialPlatformService = Depends(get_social_service),
) -> dict:
    try:
        summary = mm.complete_room_match(room_id, current_user.user_id, payload)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    room_data = summary["room"]
    p1 = room_data["player1_id"]
    p2 = room_data["player2_id"]

    for pid, p_res in summary["results"].items():
        opponent_id = p2 if pid == p1 else p1
        social.set_presence(pid, "online", None)
        social.record_match(
            user_id=pid,
            opponent_user_id=opponent_id,
            tcg_id="pokemon",
            outcome=p_res["outcome"],
        )
        rk_up = p_res.get("ranked_update")
        if rk_up and rk_up["promoted"]:
            social.push_notification(
                recipient_user_id=pid,
                kind="system",
                title=f"¡Ascenso de Liga Pokémon: {rk_up['current_league']}!",
                message=(
                    "¡Llegaste a la Arceus League (+250 Cristales y +500 Trade Credits)!"
                    if rk_up["current_league"] == "Arceus League"
                    else f"Subiste de {rk_up['previous_league']} a {rk_up['current_league']} (+50 Cristales)."
                ),
            )
    return summary