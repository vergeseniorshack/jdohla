# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from card_tcg_ia.narrative.models import AvatarExpression, DialogueTriggerType
from card_tcg_ia.narrative.service import NarrativeService


class AvatarUpdateRequest(BaseModel):
    base_silhouette: str | None = None
    expression: AvatarExpression | None = None
    outfit_id: str | None = None
    frame_id: str | None = None
    companion_or_relic_id: str | None = None
    title_badge_id: str | None = None


class SetCompanionRequest(BaseModel):
    character_id: str


class CharacterInteractRequest(BaseModel):
    trigger_type: DialogueTriggerType = "lobby_idle_poke"
    rival_character_id: str | None = None


class RecordMissionEventRequest(BaseModel):
    event_key: str
    increment: int = Field(default=1, ge=1, le=100)


class GrantProgressRequest(BaseModel):
    xp_amount: int = Field(default=0, ge=0, le=500_000)
    tomes_amount: int = Field(default=0, ge=0, le=100)


def _require_user_id(x_user_id: str | None) -> str:
    uid = (x_user_id or "").strip()
    if not uid:
        raise HTTPException(status_code=401, detail="Encabezado X-User-Id requerido.")
    return uid


def build_narrative_router(*, narrative_service: NarrativeService) -> APIRouter:
    router = APIRouter(prefix="/api/v1/narrative", tags=["narrative"])

    @router.get("/{tcg_id}/progress")
    def get_tcg_progress(
        tcg_id: str,
        x_user_id: str | None = Header(default=None, alias="X-User-Id"),
    ) -> dict[str, Any]:
        user_id = _require_user_id(x_user_id)
        try:
            return narrative_service.get_progress(user_id, tcg_id).model_dump()
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/{tcg_id}/xp")
    def grant_tcg_xp(
        tcg_id: str,
        payload: GrantProgressRequest,
        x_user_id: str | None = Header(default=None, alias="X-User-Id"),
    ) -> dict[str, Any]:
        user_id = _require_user_id(x_user_id)
        try:
            return narrative_service.grant_xp_and_tomes(
                user_id,
                tcg_id,
                xp_amount=payload.xp_amount,
                tomes_amount=payload.tomes_amount,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/{tcg_id}/level-up")
    def level_or_rank_up(
        tcg_id: str,
        x_user_id: str | None = Header(default=None, alias="X-User-Id"),
    ) -> dict[str, Any]:
        user_id = _require_user_id(x_user_id)
        try:
            return narrative_service.perform_level_or_rank_up(user_id, tcg_id)
        except PermissionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/{tcg_id}/avatar")
    def get_player_avatar(
        tcg_id: str,
        x_user_id: str | None = Header(default=None, alias="X-User-Id"),
    ) -> dict[str, Any]:
        user_id = _require_user_id(x_user_id)
        try:
            return narrative_service.get_avatar(user_id, tcg_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.patch("/{tcg_id}/avatar")
    def patch_player_avatar(
        tcg_id: str,
        payload: AvatarUpdateRequest,
        x_user_id: str | None = Header(default=None, alias="X-User-Id"),
    ) -> dict[str, Any]:
        user_id = _require_user_id(x_user_id)
        try:
            updated = narrative_service.update_avatar(
                user_id,
                tcg_id,
                base_silhouette=payload.base_silhouette,
                expression=payload.expression,
                outfit_id=payload.outfit_id,
                frame_id=payload.frame_id,
                companion_or_relic_id=payload.companion_or_relic_id,
                title_badge_id=payload.title_badge_id,
            )
            return {"avatar": updated.model_dump()}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/{tcg_id}/characters")
    def list_tcg_characters(
        tcg_id: str,
        x_user_id: str | None = Header(default=None, alias="X-User-Id"),
    ) -> dict[str, Any]:
        user_id = _require_user_id(x_user_id)
        try:
            return narrative_service.list_characters_status(user_id, tcg_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.put("/{tcg_id}/characters/companion")
    def set_tcg_companion(
        tcg_id: str,
        payload: SetCompanionRequest,
        x_user_id: str | None = Header(default=None, alias="X-User-Id"),
    ) -> dict[str, Any]:
        user_id = _require_user_id(x_user_id)
        try:
            return narrative_service.set_active_companion(user_id, tcg_id, payload.character_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/{tcg_id}/characters/{character_id}/interact")
    def interact_with_tcg_character(
        tcg_id: str,
        character_id: str,
        payload: CharacterInteractRequest,
        x_user_id: str | None = Header(default=None, alias="X-User-Id"),
    ) -> dict[str, Any]:
        user_id = _require_user_id(x_user_id)
        try:
            return narrative_service.interact_with_character(
                user_id,
                tcg_id,
                character_id,
                trigger_type=payload.trigger_type,
                rival_character_id=payload.rival_character_id,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/{tcg_id}/story")
    def get_tcg_story_and_missions(
        tcg_id: str,
        x_user_id: str | None = Header(default=None, alias="X-User-Id"),
    ) -> dict[str, Any]:
        user_id = _require_user_id(x_user_id)
        try:
            return narrative_service.get_story_and_missions(user_id, tcg_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/{tcg_id}/missions/events")
    def post_mission_event(
        tcg_id: str,
        payload: RecordMissionEventRequest,
        x_user_id: str | None = Header(default=None, alias="X-User-Id"),
    ) -> dict[str, Any]:
        user_id = _require_user_id(x_user_id)
        try:
            return narrative_service.record_mission_event(
                user_id,
                tcg_id,
                event_key=payload.event_key,
                increment=payload.increment,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/{tcg_id}/missions/{mission_id}/claim")
    def claim_tcg_mission(
        tcg_id: str,
        mission_id: str,
        x_user_id: str | None = Header(default=None, alias="X-User-Id"),
    ) -> dict[str, Any]:
        user_id = _require_user_id(x_user_id)
        try:
            return narrative_service.claim_mission_reward(user_id, tcg_id, mission_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return router