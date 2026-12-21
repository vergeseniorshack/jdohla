# free signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field

from card_tcg_ia.api.infra.idempotency import (
    IdempotencyContext,
    IdempotencyStore,
    get_default_idempotency_store,
    get_idempotency_context,
)
from card_tcg_ia.api.infra.security_guard import (
    AuthenticatedPrincipal,
    assert_actor_matches_principal,
    get_optional_principal,
)
from card_tcg_ia.menus.models import MatchMode, ReportReason
from card_tcg_ia.menus.service import (
    EmoteCooldownError,
    GiftAlreadyClaimedError,
    GiftNotFoundError,
    InvalidEmoteError,
    MenusService,
)
from card_tcg_ia.settings.models import TcgId


class ClaimGiftRequest(BaseModel):
    user_id: str = Field(min_length=2, max_length=64)


class SendEmoteRequest(BaseModel):
    user_id: str = Field(min_length=2, max_length=64)
    tcg_id: TcgId
    emote_id: str = Field(min_length=1, max_length=64)


class MuteOpponentRequest(BaseModel):
    user_id: str = Field(min_length=2, max_length=64)
    muted: bool


class ReportPlayerRequest(BaseModel):
    reporter_user_id: str = Field(min_length=2, max_length=64)
    reported_user_id: str = Field(min_length=2, max_length=64)
    tcg_id: TcgId
    reason: ReportReason
    details: str = Field(default="", max_length=300)


class ConcedeMatchRequest(BaseModel):
    user_id: str = Field(min_length=2, max_length=64)
    tcg_id: TcgId
    confirmed: bool = False


ConcedeHandler = Callable[[str, str], dict[str, Any] | None]


def build_menus_router(
    menus_service: MenusService,
    idempotency_store: IdempotencyStore | None = None,
    concede_handler: ConcedeHandler | None = None,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/menus", tags=["menus-and-match-hud"])
    idem_store = idempotency_store or get_default_idempotency_store()

    # ------------------------------------------------------------------
    # Lobby (Home), Noticias y Buzón
    # ------------------------------------------------------------------

    @router.get("/lobby/{tcg_id}")
    def get_lobby_menu(
        tcg_id: TcgId,
        user_id: str = Query(..., min_length=2, max_length=64),
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
    ) -> dict[str, Any]:
        assert_actor_matches_principal(
            principal, user_id, action_label=f"consultar lobby de {tcg_id}"
        )
        return menus_service.get_lobby_menu(tcg_id=tcg_id, user_id=user_id).model_dump(mode="json")

    @router.get("/news/{tcg_id}")
    def get_tcg_news(tcg_id: TcgId) -> dict[str, Any]:
        items = menus_service.get_news_and_events(tcg_id)
        return {
            "tcg_id": tcg_id,
            "count": len(items),
            "items": [item.model_dump(mode="json") for item in items],
        }

    @router.get("/inbox")
    def get_user_inbox(
        user_id: str = Query(..., min_length=2, max_length=64),
        tcg_id: TcgId | None = Query(default=None),
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
    ) -> dict[str, Any]:
        assert_actor_matches_principal(
            principal, user_id, action_label="consultar buzón de regalos"
        )
        items = menus_service.get_inbox(user_id=user_id, tcg_id=tcg_id)
        return {
            "user_id": user_id,
            "count": len(items),
            "unclaimed_count": sum(1 for g in items if not g.claimed),
            "gifts": [g.model_dump(mode="json") for g in items],
        }

    @router.post("/inbox/{gift_id}/claim")
    def claim_inbox_gift(
        gift_id: str,
        payload: ClaimGiftRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor = assert_actor_matches_principal(
            principal, payload.user_id, action_label="reclamar regalo del buzón"
        )

        def _op() -> dict[str, Any]:
            try:
                gift = menus_service.claim_gift(user_id=payload.user_id, gift_id=gift_id)
                return gift.model_dump(mode="json")
            except GiftNotFoundError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except GiftAlreadyClaimedError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope=f"menus:inbox:claim:{gift_id}",
            actor_id=actor,
            payload=payload,
            response=response,
            operation=_op,
        )

    # ------------------------------------------------------------------
    # Menú In-Match y Acciones en Partida
    # ------------------------------------------------------------------

    @router.get("/match/{tcg_id}")
    def get_match_menu(
        tcg_id: TcgId,
        user_id: str = Query(..., min_length=2, max_length=64),
        mode: MatchMode = Query(default="pvp"),
        game_id: str | None = Query(default=None),
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
    ) -> dict[str, Any]:
        assert_actor_matches_principal(
            principal, user_id, action_label=f"consultar menú en partida de {tcg_id}"
        )
        return menus_service.get_match_menu(
            tcg_id=tcg_id,
            user_id=user_id,
            mode=mode,
            game_id=game_id,
        ).model_dump(mode="json")

    @router.post("/match/{game_id}/emote")
    def send_match_emote(
        game_id: str,
        payload: SendEmoteRequest,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
    ) -> dict[str, Any]:
        assert_actor_matches_principal(
            principal, payload.user_id, action_label="enviar emote en partida"
        )
        try:
            event = menus_service.send_emote(
                game_id=game_id,
                tcg_id=payload.tcg_id,
                sender_user_id=payload.user_id,
                emote_id=payload.emote_id,
            )
            return event.model_dump(mode="json")
        except InvalidEmoteError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except EmoteCooldownError as exc:
            raise HTTPException(status_code=429, detail=str(exc)) from exc

    @router.post("/match/{game_id}/mute")
    def mute_match_opponent(
        game_id: str,
        payload: MuteOpponentRequest,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
    ) -> dict[str, Any]:
        assert_actor_matches_principal(
            principal, payload.user_id, action_label="silenciar oponente en partida"
        )
        muted = menus_service.set_opponent_muted(
            game_id=game_id,
            user_id=payload.user_id,
            muted=payload.muted,
        )
        return {"game_id": game_id, "user_id": payload.user_id, "opponent_muted": muted}

    @router.post("/match/{game_id}/report")
    def report_match_player(
        game_id: str,
        payload: ReportPlayerRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor = assert_actor_matches_principal(
            principal, payload.reporter_user_id, action_label="reportar jugador en partida"
        )
        if payload.reporter_user_id == payload.reported_user_id:
            raise HTTPException(status_code=400, detail="No puedes reportarte a ti mismo.")

        def _op() -> dict[str, Any]:
            record = menus_service.report_player(
                game_id=game_id,
                tcg_id=payload.tcg_id,
                reporter_user_id=payload.reporter_user_id,
                reported_user_id=payload.reported_user_id,
                reason=payload.reason,
                details=payload.details,
            )
            return record.model_dump(mode="json")

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope=f"menus:match:report:{game_id}",
            actor_id=actor,
            payload=payload,
            response=response,
            operation=_op,
        )

    @router.post("/match/{game_id}/concede")
    def concede_match(
        game_id: str,
        payload: ConcedeMatchRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor = assert_actor_matches_principal(
            principal, payload.user_id, action_label="abandonar o rendirse en partida"
        )
        match_menu = menus_service.get_match_menu(
            tcg_id=payload.tcg_id,
            user_id=payload.user_id,
            game_id=game_id,
        )
        if match_menu.confirm_concede and not payload.confirmed:
            raise HTTPException(
                status_code=400,
                detail="Tienes activada la confirmación de rendición; envía confirmed=true.",
            )

        def _op() -> dict[str, Any]:
            duel_result = (
                concede_handler(game_id, payload.user_id)
                if concede_handler is not None
                else None
            )
            return {
                "game_id": game_id,
                "tcg_id": payload.tcg_id,
                "conceded_by": payload.user_id,
                "conceded_at": datetime.now(timezone.utc).isoformat(),
                "duel_closed": duel_result is not None,
                "duel_result": duel_result,
            }

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope=f"menus:match:concede:{game_id}",
            actor_id=actor,
            payload=payload,
            response=response,
            operation=_op,
        )

    return router