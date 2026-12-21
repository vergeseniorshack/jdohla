# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
﻿from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from card_tcg_ia.api.routers.auth_router import get_current_user
from card_tcg_ia.api.routers.magic.magic_progression_router import (
    MAGIC_ASSESSMENT_ENGINE,
    MAGIC_PROGRESSION_SERVICE,
)
from card_tcg_ia.api.routers.social_router import get_social_service
from card_tcg_ia.auth.models import UserPublicProfile
from card_tcg_ia.progression.magic.magic_matchmaking import MagicMatchmakingAndSparkyService
from card_tcg_ia.progression.magic.magic_models import (
    CompleteMagicRoomRequest,
    MagicBotChallengeRequest,
    MagicMatchmakingRequest,
    MagicMatchRoom,
    MagicQueueResponse,
    MagicRankedProfile,
)
from card_tcg_ia.social.service import SocialPlatformService

router = APIRouter(
    prefix="/api/v1/matchmaking/magic",
    tags=["Magic: The Gathering Matchmaking (Bo1/Bo3/Brawl), Mythic Ladder & Sparky"],
)

MAGIC_MATCHMAKING_SERVICE = MagicMatchmakingAndSparkyService(
    MAGIC_PROGRESSION_SERVICE,
    MAGIC_ASSESSMENT_ENGINE,
)


def get_magic_matchmaking_service() -> MagicMatchmakingAndSparkyService:
    return MAGIC_MATCHMAKING_SERVICE


@router.get("/ranked", response_model=MagicRankedProfile)
def get_my_magic_ranked_status(
    current_user: UserPublicProfile = Depends(get_current_user),
    mm: MagicMatchmakingAndSparkyService = Depends(get_magic_matchmaking_service),
) -> MagicRankedProfile:
    return mm.get_ranked_profile(current_user.user_id)


@router.post("/queue", response_model=MagicQueueResponse)
def enqueue_magic_matchmaking(
    payload: MagicMatchmakingRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    mm: MagicMatchmakingAndSparkyService = Depends(get_magic_matchmaking_service),
    social: SocialPlatformService = Depends(get_social_service),
) -> MagicQueueResponse:
    try:
        res = mm.enqueue_pvp(current_user.user_id, payload)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if res.status == "searching":
        social.set_presence(
            current_user.user_id,
            "looking_for_match",
            f"Buscando partida MTG ({payload.match_format})",
        )
    elif res.room is not None:
        social.set_presence(
            res.room.player1_id, "in_duel", f"En partida MTG ({payload.match_format})"
        )
        social.set_presence(
            res.room.player2_id, "in_duel", f"En partida MTG ({payload.match_format})"
        )
    return res


@router.delete("/queue")
def cancel_magic_matchmaking_queue(
    current_user: UserPublicProfile = Depends(get_current_user),
    mm: MagicMatchmakingAndSparkyService = Depends(get_magic_matchmaking_service),
    social: SocialPlatformService = Depends(get_social_service),
) -> dict[str, bool]:
    cancelled = mm.cancel_queue(current_user.user_id)
    if cancelled:
        social.set_presence(current_user.user_id, "online", None)
    return {"cancelled": cancelled}


@router.get("/bot-challenges")
def list_magic_bot_challenges(
    current_user: UserPublicProfile = Depends(get_current_user),
    mm: MagicMatchmakingAndSparkyService = Depends(get_magic_matchmaking_service),
) -> list[dict]:
    return mm.list_bot_challenges(current_user.user_id)


@router.post("/bot-challenges/start", response_model=MagicMatchRoom)
def start_magic_bot_challenge(
    payload: MagicBotChallengeRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    mm: MagicMatchmakingAndSparkyService = Depends(get_magic_matchmaking_service),
    social: SocialPlatformService = Depends(get_social_service),
) -> MagicMatchRoom:
    try:
        room = mm.start_bot_challenge(current_user.user_id, payload)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    social.set_presence(
        current_user.user_id, "in_duel", f"MTG Bot Challenge ({payload.difficulty})"
    )
    return room


@router.post("/rooms/{room_id}/complete")
def complete_magic_match_room(
    room_id: str,
    payload: CompleteMagicRoomRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    mm: MagicMatchmakingAndSparkyService = Depends(get_magic_matchmaking_service),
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
            tcg_id="magic",
            outcome=p_res["outcome"],
        )
        rk_up = p_res.get("ranked_update")
        if rk_up and rk_up["promoted"]:
            social.push_notification(
                recipient_user_id=pid,
                kind="system",
                title=f"¡Ascenso MTG Arena: {rk_up['current_rank']}!",
                message=(
                    "¡Alcanzaste el rango Mythic (+300 Gemas y +1000 Oro)!"
                    if str(rk_up["current_rank"]).startswith("Mythic")
                    else f"Subiste de {rk_up['previous_rank']} a {rk_up['current_rank']}."
                ),
            )
    return summary