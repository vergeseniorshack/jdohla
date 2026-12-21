# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field

from card_tcg_ia.api.infra.idempotency import (
    MAX_BUNDLE_DISTINCT_ITEMS,
    MAX_DECK_PAYLOAD_CARDS,
    IdempotencyContext,
    IdempotencyStore,
    get_default_idempotency_store,
    get_idempotency_context,
)
from card_tcg_ia.api.infra.security_guard import (
    AuthenticatedPrincipal,
    assert_actor_matches_principal,
    assert_time_override_allowed,
    get_optional_principal,
)
from card_tcg_ia.social.p2p_exchange import (
    CardBundleItem,
    P2PExchangeService,
    SupportedExchangeTCG,
)


class UpsertInventoryRequest(BaseModel):
    user_id: str = Field(min_length=2, max_length=64)
    tcg_id: SupportedExchangeTCG
    cards: list[CardBundleItem] = Field(min_length=1, max_length=MAX_BUNDLE_DISTINCT_ITEMS)


class CreateTradeOfferRequest(BaseModel):
    tcg_id: SupportedExchangeTCG
    proposer_user_id: str = Field(min_length=2, max_length=64)
    recipient_user_id: str = Field(min_length=2, max_length=64)
    offered_cards: list[CardBundleItem] = Field(min_length=1, max_length=MAX_BUNDLE_DISTINCT_ITEMS)
    requested_cards: list[CardBundleItem] = Field(min_length=1, max_length=MAX_BUNDLE_DISTINCT_ITEMS)
    enforce_rarity_parity: bool = True
    expires_in_hours: int = Field(default=48, ge=1, le=168)
    note: str = Field(default="", max_length=240)


class ResolveTradeOfferRequest(BaseModel):
    acting_user_id: str = Field(min_length=2, max_length=64)
    as_of_iso: str | None = None


class CreateDeckLoanRequest(BaseModel):
    tcg_id: SupportedExchangeTCG
    owner_user_id: str = Field(min_length=2, max_length=64)
    borrower_user_id: str = Field(min_length=2, max_length=64)
    deck_name: str = Field(min_length=2, max_length=120)
    deck_cards: list[str] = Field(min_length=1, max_length=MAX_DECK_PAYLOAD_CARDS)
    duration_hours: int = Field(default=48, ge=1, le=168)
    allowed_contexts: list[str] | None = Field(default=None, max_length=10)


class VerifyLoanPlayableRequest(BaseModel):
    borrower_user_id: str = Field(min_length=2, max_length=64)
    match_context: str = Field(default="friendly", max_length=32)
    as_of_iso: str | None = None


class EndDeckLoanRequest(BaseModel):
    acting_user_id: str = Field(min_length=2, max_length=64)
    action: Literal["return", "revoke"]


def build_p2p_exchange_router(
    exchange_service: P2PExchangeService,
    idempotency_store: IdempotencyStore | None = None,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/social/exchange", tags=["p2p-trade-and-deck-loans"])
    idem_store = idempotency_store or get_default_idempotency_store()

    @router.post("/inventory")
    def upsert_tradable_inventory(
        payload: UpsertInventoryRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor = assert_actor_matches_principal(
            principal, payload.user_id, action_label="modificar inventario P2P"
        )

        def _op() -> dict[str, Any]:
            try:
                items = exchange_service.upsert_inventory(
                    user_id=payload.user_id,
                    tcg_id=payload.tcg_id,
                    cards=payload.cards,
                )
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            return {"user_id": payload.user_id, "tcg_id": payload.tcg_id, "inventory": items}

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope="p2p:inventory:upsert",
            actor_id=actor,
            payload=payload,
            response=response,
            operation=_op,
        )

    @router.get("/inventory/{user_id}")
    def get_tradable_inventory(
        user_id: str,
        tcg_id: str = Query(..., description="duel_monsters, pokemon o magic"),
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
    ) -> dict[str, Any]:
        _ = principal
        items = exchange_service.list_user_inventory(user_id=user_id, tcg_id=tcg_id)
        return {"user_id": user_id, "tcg_id": tcg_id, "count": len(items), "inventory": items}

    @router.post("/trades")
    def create_p2p_trade_offer(
        payload: CreateTradeOfferRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor = assert_actor_matches_principal(
            principal, payload.proposer_user_id, action_label="proponer una oferta P2P"
        )

        def _op() -> dict[str, Any]:
            try:
                offer = exchange_service.create_trade_offer(
                    tcg_id=payload.tcg_id,
                    proposer_user_id=payload.proposer_user_id,
                    recipient_user_id=payload.recipient_user_id,
                    offered_cards=payload.offered_cards,
                    requested_cards=payload.requested_cards,
                    enforce_rarity_parity=payload.enforce_rarity_parity,
                    expires_in_hours=payload.expires_in_hours,
                    note=payload.note,
                )
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            return offer.model_dump()

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope="p2p:trades:create",
            actor_id=actor,
            payload=payload,
            response=response,
            operation=_op,
        )

    @router.get("/trades")
    def list_p2p_trade_offers(
        user_id: str | None = Query(default=None),
        tcg_id: str | None = Query(default=None),
        status: str | None = Query(default=None),
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
    ) -> dict[str, Any]:
        effective_user_id = user_id
        if principal is not None and not principal.is_admin_or_judge:
            if user_id is not None and user_id != principal.user_id:
                raise HTTPException(
                    status_code=403,
                    detail="No puedes consultar el historial privado de ofertas de otro usuario.",
                )
            effective_user_id = principal.user_id

        offers = [
            o.model_dump()
            for o in exchange_service.list_trade_offers(
                user_id=effective_user_id, tcg_id=tcg_id, status=status
            )
        ]
        return {"count": len(offers), "offers": offers}

    @router.post("/trades/{offer_id}/accept")
    def accept_p2p_trade_offer(
        offer_id: str,
        payload: ResolveTradeOfferRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor = assert_actor_matches_principal(
            principal, payload.acting_user_id, action_label="aceptar una oferta P2P"
        )
        assert_time_override_allowed(principal, payload.as_of_iso)

        def _op() -> dict[str, Any]:
            try:
                offer = exchange_service.accept_trade_offer(
                    offer_id,
                    acting_user_id=payload.acting_user_id,
                    as_of_iso=payload.as_of_iso,
                )
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            return offer.model_dump()

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope=f"p2p:trades:accept:{offer_id}",
            actor_id=actor,
            payload=payload,
            response=response,
            operation=_op,
        )

    @router.post("/trades/{offer_id}/{action}")
    def cancel_or_reject_p2p_trade(
        offer_id: str,
        action: Literal["cancel", "reject"],
        payload: ResolveTradeOfferRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor = assert_actor_matches_principal(
            principal, payload.acting_user_id, action_label=f"ejecutar '{action}' en oferta P2P"
        )

        def _op() -> dict[str, Any]:
            try:
                offer = exchange_service.cancel_or_reject_trade_offer(
                    offer_id,
                    acting_user_id=payload.acting_user_id,
                    action=action,
                )
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            return offer.model_dump()

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope=f"p2p:trades:{action}:{offer_id}",
            actor_id=actor,
            payload=payload,
            response=response,
            operation=_op,
        )

    @router.post("/loans")
    def create_temporary_deck_loan(
        payload: CreateDeckLoanRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor = assert_actor_matches_principal(
            principal, payload.owner_user_id, action_label="prestar un mazo propio"
        )

        def _op() -> dict[str, Any]:
            try:
                loan = exchange_service.create_deck_loan(
                    tcg_id=payload.tcg_id,
                    owner_user_id=payload.owner_user_id,
                    borrower_user_id=payload.borrower_user_id,
                    deck_name=payload.deck_name,
                    deck_cards=payload.deck_cards,
                    duration_hours=payload.duration_hours,
                    allowed_contexts=payload.allowed_contexts,
                )
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            return loan.model_dump()

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope="p2p:loans:create",
            actor_id=actor,
            payload=payload,
            response=response,
            operation=_op,
        )

    @router.get("/loans")
    def list_temporary_deck_loans(
        user_id: str | None = Query(default=None),
        tcg_id: str | None = Query(default=None),
        status: str | None = Query(default=None),
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
    ) -> dict[str, Any]:
        effective_user_id = user_id
        if principal is not None and not principal.is_admin_or_judge:
            if user_id is not None and user_id != principal.user_id:
                raise HTTPException(
                    status_code=403,
                    detail="No puedes listar préstamos privados de otro jugador.",
                )
            effective_user_id = principal.user_id

        loans = [
            l.model_dump()
            for l in exchange_service.list_deck_loans(
                user_id=effective_user_id, tcg_id=tcg_id, status=status
            )
        ]
        return {"count": len(loans), "loans": loans}

    @router.post("/loans/{loan_id}/verify")
    def verify_borrowed_deck_playability(
        loan_id: str,
        payload: VerifyLoanPlayableRequest,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
    ) -> dict[str, Any]:
        assert_actor_matches_principal(
            principal, payload.borrower_user_id, action_label="verificar uso de mazo prestado"
        )
        assert_time_override_allowed(principal, payload.as_of_iso)
        try:
            return exchange_service.verify_loan_playable(
                loan_id,
                borrower_user_id=payload.borrower_user_id,
                match_context=payload.match_context,
                as_of_iso=payload.as_of_iso,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.post("/loans/{loan_id}/end")
    def end_temporary_deck_loan(
        loan_id: str,
        payload: EndDeckLoanRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor = assert_actor_matches_principal(
            principal, payload.acting_user_id, action_label="finalizar o revocar préstamo"
        )

        def _op() -> dict[str, Any]:
            try:
                loan = exchange_service.end_deck_loan(
                    loan_id,
                    acting_user_id=payload.acting_user_id,
                    action=payload.action,
                )
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            return loan.model_dump()

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope=f"p2p:loans:end:{loan_id}",
            actor_id=actor,
            payload=payload,
            response=response,
            operation=_op,
        )

    return router