# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field

from card_tcg_ia.api.infra.idempotency import (
    MAX_BANLIST_ITEMS,
    MAX_CUBE_PAYLOAD_CARDS,
    MAX_DECK_PAYLOAD_CARDS,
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
from card_tcg_ia.progression.draft_service import (
    DraftAndFormatService,
    DraftMode,
    SupportedDraftTCG,
    validate_deck_against_custom_ruleset,
)


class CreateCustomRulesetRequest(BaseModel):
    tcg_id: SupportedDraftTCG
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=600)
    min_deck_size: int = Field(default=40, ge=1, le=MAX_DECK_PAYLOAD_CARDS)
    max_deck_size: int = Field(default=60, ge=1, le=MAX_DECK_PAYLOAD_CARDS)
    max_copies_per_card: int = Field(default=3, ge=1, le=99)
    singleton: bool = False
    allowed_rarities: list[str] = Field(default_factory=list, max_length=20)
    banned_cards: list[str] = Field(default_factory=list, max_length=MAX_BANLIST_ITEMS)
    restricted_cards: dict[str, int] = Field(default_factory=dict)
    starting_life: int | None = None
    prize_cards: int | None = None
    created_by: str | None = Field(default=None, max_length=64)


class ValidateCustomDeckRequest(BaseModel):
    deck_cards: list[str] = Field(default_factory=list, max_length=MAX_DECK_PAYLOAD_CARDS)
    card_rarities: dict[str, str] = Field(default_factory=dict)


class CreateDraftRoomRequest(BaseModel):
    tcg_id: SupportedDraftTCG
    host_user_id: str = Field(min_length=2, max_length=64)
    mode: DraftMode = "booster_draft"
    ruleset_id: str | None = None
    max_seats: int = Field(default=4, ge=2, le=16)
    packs_per_player: int = Field(default=3, ge=1, le=12)
    pack_size: int = Field(default=15, ge=1, le=30)
    cube_cards: list[Any] = Field(default_factory=list, max_length=MAX_CUBE_PAYLOAD_CARDS)
    auto_fill_bots: bool = False


class JoinDraftRoomRequest(BaseModel):
    user_id: str = Field(min_length=2, max_length=64)
    is_bot: bool = False


class StartDraftRoomRequest(BaseModel):
    rng_seed: int | None = None
    acting_user_id: str | None = Field(default=None, max_length=64)


class MakeDraftPickRequest(BaseModel):
    user_id: str = Field(min_length=2, max_length=64)
    card_id: str = Field(min_length=1, max_length=120)


class SubmitDraftDeckRequest(BaseModel):
    user_id: str = Field(min_length=2, max_length=64)
    deck_cards: list[str] = Field(default_factory=list, max_length=MAX_DECK_PAYLOAD_CARDS)


def build_draft_router(
    draft_service: DraftAndFormatService,
    idempotency_store: IdempotencyStore | None = None,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/draft", tags=["custom-formats-and-draft"])
    idem_store = idempotency_store or get_default_idempotency_store()

    @router.post("/rulesets")
    def create_custom_ruleset(
        payload: CreateCustomRulesetRequest,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
    ) -> dict[str, Any]:
        creator = payload.created_by
        if creator is not None:
            assert_actor_matches_principal(
                principal, creator, action_label="crear un formato personalizado"
            )
        elif principal is not None:
            creator = principal.user_id

        try:
            ruleset = draft_service.create_ruleset(
                tcg_id=payload.tcg_id,
                name=payload.name,
                description=payload.description,
                min_deck_size=payload.min_deck_size,
                max_deck_size=payload.max_deck_size,
                max_copies_per_card=payload.max_copies_per_card,
                singleton=payload.singleton,
                allowed_rarities=payload.allowed_rarities,
                banned_cards=payload.banned_cards,
                restricted_cards=payload.restricted_cards,
                starting_life=payload.starting_life,
                prize_cards=payload.prize_cards,
                created_by=creator,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return ruleset.model_dump()

    @router.get("/rulesets")
    def list_custom_rulesets(tcg_id: str | None = Query(default=None)) -> dict[str, Any]:
        items = [r.model_dump() for r in draft_service.list_rulesets(tcg_id=tcg_id)]
        return {"count": len(items), "rulesets": items}

    @router.post("/rulesets/{ruleset_id}/validate-deck")
    def validate_deck_in_custom_ruleset(
        ruleset_id: str, payload: ValidateCustomDeckRequest
    ) -> dict[str, Any]:
        ruleset = draft_service.get_ruleset(ruleset_id)
        if ruleset is None:
            raise HTTPException(status_code=404, detail=f"Ruleset '{ruleset_id}' no encontrado.")
        try:
            return validate_deck_against_custom_ruleset(
                ruleset=ruleset,
                deck_cards=payload.deck_cards,
                card_rarities=payload.card_rarities,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/rooms")
    def create_draft_room(
        payload: CreateDraftRoomRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor = assert_actor_matches_principal(
            principal, payload.host_user_id, action_label="abrir una sala Draft/Sealed"
        )

        def _op() -> dict[str, Any]:
            try:
                room = draft_service.create_room(
                    tcg_id=payload.tcg_id,
                    host_user_id=payload.host_user_id,
                    mode=payload.mode,
                    ruleset_id=payload.ruleset_id,
                    max_seats=payload.max_seats,
                    packs_per_player=payload.packs_per_player,
                    pack_size=payload.pack_size,
                    cube_cards=payload.cube_cards,
                    auto_fill_bots=payload.auto_fill_bots,
                )
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            return draft_service.get_room_view(room.room_id, viewer_user_id=payload.host_user_id)

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope="draft:rooms:create",
            actor_id=actor,
            payload=payload,
            response=response,
            operation=_op,
        )

    @router.get("/rooms/{room_id}")
    def get_draft_room_state(
        room_id: str,
        viewer_user_id: str | None = Query(default=None),
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
    ) -> dict[str, Any]:
        effective_viewer = viewer_user_id
        if principal is not None:
            if (
                viewer_user_id is not None
                and viewer_user_id != principal.user_id
                and not principal.is_admin_or_judge
            ):
                raise HTTPException(
                    status_code=403,
                    detail="Fog of War: no puedes espiar el sobre ni el pool privado de otro asiento.",
                )
            if effective_viewer is None:
                effective_viewer = principal.user_id

        try:
            return draft_service.get_room_view(room_id, viewer_user_id=effective_viewer)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.post("/rooms/{room_id}/join")
    def join_draft_room(
        room_id: str,
        payload: JoinDraftRoomRequest,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
    ) -> dict[str, Any]:
        if not payload.is_bot:
            assert_actor_matches_principal(
                principal, payload.user_id, action_label="ocupar asiento en sala Draft"
            )
        elif principal is not None:
            room = draft_service.get_room(room_id)
            if (
                room is not None
                and principal.user_id != room.host_user_id
                and not principal.is_admin_or_judge
            ):
                raise HTTPException(
                    status_code=403,
                    detail="Solo el anfitrión de la sala puede agregar bots.",
                )

        try:
            draft_service.join_room(room_id, payload.user_id, is_bot=payload.is_bot)
            return draft_service.get_room_view(room_id, viewer_user_id=payload.user_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/rooms/{room_id}/start")
    def start_draft_room(
        room_id: str,
        payload: StartDraftRoomRequest,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
    ) -> dict[str, Any]:
        room = draft_service.get_room(room_id)
        if room is None:
            raise HTTPException(status_code=404, detail=f"Sala '{room_id}' no encontrada.")

        if principal is not None:
            if principal.user_id != room.host_user_id and not principal.is_admin_or_judge:
                raise HTTPException(
                    status_code=403,
                    detail="Solo el anfitrión (host_user_id) puede iniciar el reparto de sobres.",
                )
            viewer = principal.user_id
        else:
            if payload.acting_user_id and payload.acting_user_id != room.host_user_id:
                raise HTTPException(
                    status_code=403,
                    detail="Solo el anfitrión (host_user_id) puede iniciar el reparto de sobres.",
                )
            viewer = room.host_user_id

        try:
            draft_service.start_room(room_id, rng_seed=payload.rng_seed)
            return draft_service.get_room_view(room_id, viewer_user_id=viewer)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/rooms/{room_id}/pick")
    def make_draft_pick(
        room_id: str,
        payload: MakeDraftPickRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor = assert_actor_matches_principal(
            principal, payload.user_id, action_label="realizar un pick en sala Draft"
        )

        def _op() -> dict[str, Any]:
            try:
                draft_service.make_pick(room_id, payload.user_id, payload.card_id)
                return draft_service.get_room_view(room_id, viewer_user_id=payload.user_id)
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope=f"draft:rooms:pick:{room_id}",
            actor_id=actor,
            payload=payload,
            response=response,
            operation=_op,
        )

    @router.post("/rooms/{room_id}/submit-deck")
    def submit_temporary_draft_deck(
        room_id: str,
        payload: SubmitDraftDeckRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor = assert_actor_matches_principal(
            principal, payload.user_id, action_label="enviar mazo temporal de Draft"
        )

        def _op() -> dict[str, Any]:
            try:
                result = draft_service.submit_temporary_deck(
                    room_id, payload.user_id, payload.deck_cards
                )
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

            if not result["is_legal"]:
                raise HTTPException(status_code=422, detail=result)
            return result

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope=f"draft:rooms:submit-deck:{room_id}",
            actor_id=actor,
            payload=payload,
            response=response,
            operation=_op,
        )

    return router