# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
﻿from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from card_tcg_ia.api.routers.auth_router import get_current_user
from card_tcg_ia.api.routers.social_router import get_social_service
from card_tcg_ia.api.routers.ygo.ygo_progression_router import (
    YGO_ASSESSMENT_ENGINE,
    YGO_PROGRESSION_SERVICE,
)
from card_tcg_ia.auth.models import UserPublicProfile
from card_tcg_ia.progression.ygo.models import (
    CompleteRoomDuelRequest,
    GateChallengeRequest,
    MatchmakingEnqueueRequest,
    MatchmakingQueueResponse,
    YgoDuelRoom,
    YgoRankedProfile,
)
from card_tcg_ia.progression.ygo.ygo_matchmaking import YgoMatchmakingAndGateService
from card_tcg_ia.social.service import SocialPlatformService

router = APIRouter(
    prefix="/api/v1/matchmaking/duel_monsters",
    tags=["Yu-Gi-Oh! Matchmaking PvP, Ranked & The Gate"],
)

YGO_MATCHMAKING_SERVICE = YgoMatchmakingAndGateService(
    YGO_PROGRESSION_SERVICE,
    YGO_ASSESSMENT_ENGINE,
)


def get_ygo_matchmaking_service() -> YgoMatchmakingAndGateService:
    return YGO_MATCHMAKING_SERVICE


@router.get("/ranked", response_model=YgoRankedProfile)
def get_my_ygo_ranked_status(
    current_user: UserPublicProfile = Depends(get_current_user),
    mm: YgoMatchmakingAndGateService = Depends(get_ygo_matchmaking_service),
) -> YgoRankedProfile:
    return mm.get_ranked_profile(current_user.user_id)


@router.post("/queue", response_model=MatchmakingQueueResponse)
def enqueue_ygo_matchmaking(
    payload: MatchmakingEnqueueRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    mm: YgoMatchmakingAndGateService = Depends(get_ygo_matchmaking_service),
    social: SocialPlatformService = Depends(get_social_service),
) -> MatchmakingQueueResponse:
    try:
        res = mm.enqueue_pvp(current_user.user_id, payload)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    if res.status == "searching":
        social.set_presence(
            current_user.user_id, "looking_for_match", f"Buscando duelo {payload.mode}"
        )
    elif res.room is not None:
        social.set_presence(res.room.player1_id, "in_duel", f"En duelo {payload.mode}")
        social.set_presence(res.room.player2_id, "in_duel", f"En duelo {payload.mode}")
    return res


@router.delete("/queue")
def cancel_ygo_matchmaking_queue(
    current_user: UserPublicProfile = Depends(get_current_user),
    mm: YgoMatchmakingAndGateService = Depends(get_ygo_matchmaking_service),
    social: SocialPlatformService = Depends(get_social_service),
) -> dict[str, bool]:
    cancelled = mm.cancel_queue(current_user.user_id)
    if cancelled:
        social.set_presence(current_user.user_id, "online", None)
    return {"cancelled": cancelled}


@router.get("/gate/bosses")
def list_ygo_gate_bosses(
    current_user: UserPublicProfile = Depends(get_current_user),
    mm: YgoMatchmakingAndGateService = Depends(get_ygo_matchmaking_service),
) -> list[dict]:
    return mm.list_gate_bosses(current_user.user_id)


@router.post("/gate/challenge", response_model=YgoDuelRoom)
def challenge_ygo_gate_duelist(
    payload: GateChallengeRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    mm: YgoMatchmakingAndGateService = Depends(get_ygo_matchmaking_service),
    social: SocialPlatformService = Depends(get_social_service),
) -> YgoDuelRoom:
    try:
        room = mm.start_gate_challenge(current_user.user_id, payload)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    social.set_presence(
        current_user.user_id, "in_duel", f"Portal Nv.{payload.gate_level}"
    )
    return room


@router.post("/rooms/{room_id}/complete")
def complete_ygo_duel_room(
    room_id: str,
    payload: CompleteRoomDuelRequest,
    current_user: UserPublicProfile = Depends(get_current_user),
    mm: YgoMatchmakingAndGateService = Depends(get_ygo_matchmaking_service),
    social: SocialPlatformService = Depends(get_social_service),
) -> dict:
    try:
        summary = mm.complete_room_duel(room_id, current_user.user_id, payload)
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
            tcg_id="duel_monsters",
            outcome=p_res["outcome"],
        )
        rk_up = p_res.get("ranked_update")
        if rk_up and rk_up["promoted"]:
            social.push_notification(
                recipient_user_id=pid,
                kind="system",
                title=f"¡Ascenso Ranked: {rk_up['current_rank']}!",
                message=(
                    "¡Te coronaste como King of Games (+200 Gemas)!"
                    if rk_up["current_rank"] == "King of Games"
                    else f"Subiste de {rk_up['previous_rank']} a {rk_up['current_rank']} (+30 Gemas)."
                ),
            )
    return summary