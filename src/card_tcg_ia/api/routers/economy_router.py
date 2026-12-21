# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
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
from card_tcg_ia.economy.currency_service import (
    CurrencyCode,
    MultiTCGCurrencyAndPaymentService,
)
from card_tcg_ia.economy.store_service import VirtualStoreService


class ClaimGameplayRewardRequest(BaseModel):
    user_id: str = Field(min_length=2, max_length=64)
    tcg_id: Literal["duel_monsters", "pokemon", "magic"]
    milestone_type: str = Field(min_length=3, max_length=64)
    unique_milestone_id: str = Field(min_length=2, max_length=80)


class CreateGemCheckoutRequest(BaseModel):
    user_id: str = Field(min_length=2, max_length=64)
    package_sku: str = Field(min_length=3, max_length=64)
    country_code: str = Field(default="CO", min_length=2, max_length=3)
    currency_override: str | None = Field(default=None, max_length=4)
    success_url: str = Field(
        default="http://localhost:3000/store/payment-success", max_length=240
    )
    cancel_url: str = Field(
        default="http://localhost:3000/store/payment-cancelled", max_length=240
    )


class ExchangeGemsToSoftRequest(BaseModel):
    user_id: str = Field(min_length=2, max_length=64)
    tcg_id: Literal["duel_monsters", "pokemon", "magic"]
    gems_to_spend: int = Field(ge=10, le=50000)


class StorePurchaseRequest(BaseModel):
    user_id: str = Field(min_length=2, max_length=64)
    item_sku: str = Field(min_length=3, max_length=80)
    pay_with_currency: CurrencyCode
    quantity: int = Field(default=1, ge=1, le=20)


class EquipCosmeticRequest(BaseModel):
    user_id: str = Field(min_length=2, max_length=64)
    item_sku: str = Field(min_length=3, max_length=80)


def build_economy_router(
    currency_service: MultiTCGCurrencyAndPaymentService,
    store_service: VirtualStoreService | None = None,
    idempotency_store: IdempotencyStore | None = None,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/economy", tags=["economy-currencies-store-and-payments"])
    idem_store = idempotency_store or get_default_idempotency_store()
    active_store = store_service or VirtualStoreService(currency_service=currency_service)

    # ==================== E1: Billeteras, Ledger HMAC y Pagos Stripe ====================

    @router.get("/wallets/{user_id}")
    def get_player_wallets(
        user_id: str,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
    ) -> dict[str, Any]:
        assert_actor_matches_principal(
            principal, user_id, action_label="consultar saldos privados de billetera"
        )
        return currency_service.get_user_wallets_summary(user_id)

    @router.get("/ledger/{user_id}")
    def get_player_crypto_ledger(
        user_id: str,
        currency_code: str | None = Query(default=None),
        limit: int = Query(default=50, ge=1, le=200),
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
    ) -> dict[str, Any]:
        assert_actor_matches_principal(
            principal, user_id, action_label="consultar libro contable de transacciones"
        )
        entries = currency_service.list_user_ledger(
            user_id, currency_code=currency_code, limit=limit
        )
        integrity = currency_service.verify_user_ledger_integrity(user_id)
        return {
            "user_id": user_id,
            "count": len(entries),
            "integrity": integrity,
            "entries": entries,
        }

    @router.post("/rewards/claim")
    def claim_quest_or_level_reward(
        payload: ClaimGameplayRewardRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor = assert_actor_matches_principal(
            principal, payload.user_id, action_label="reclamar recompensa de misión o nivel"
        )

        def _op() -> dict[str, Any]:
            try:
                return currency_service.grant_gameplay_reward(
                    user_id=payload.user_id,
                    tcg_id=payload.tcg_id,
                    milestone_type=payload.milestone_type,
                    unique_milestone_id=payload.unique_milestone_id,
                )
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope="economy:rewards:claim",
            actor_id=actor,
            payload=payload,
            response=response,
            operation=_op,
        )

    @router.get("/gems/packages")
    def list_localized_gem_packages(
        country_code: str = Query(default="CO", min_length=2, max_length=3),
        currency: str | None = Query(default=None, max_length=4),
    ) -> dict[str, Any]:
        return currency_service.list_localized_gem_packages(
            country_code=country_code,
            currency_override=currency,
        )

    @router.post("/gems/checkout")
    def create_gem_checkout_session(
        payload: CreateGemCheckoutRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor = assert_actor_matches_principal(
            principal, payload.user_id, action_label="iniciar compra de Gemas Nexus"
        )

        def _op() -> dict[str, Any]:
            try:
                return currency_service.create_stripe_gem_checkout_session(
                    user_id=payload.user_id,
                    package_sku=payload.package_sku,
                    country_code=payload.country_code,
                    currency_override=payload.currency_override,
                    success_url=payload.success_url,
                    cancel_url=payload.cancel_url,
                )
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope="economy:gems:checkout",
            actor_id=actor,
            payload=payload,
            response=response,
            operation=_op,
        )

    @router.post("/gems/exchange")
    def convert_gems_to_tcg_soft_currency(
        payload: ExchangeGemsToSoftRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor = assert_actor_matches_principal(
            principal, payload.user_id, action_label="convertir Gemas Nexus a moneda TCG"
        )

        def _op() -> dict[str, Any]:
            try:
                return currency_service.exchange_gems_to_tcg_currency(
                    user_id=payload.user_id,
                    tcg_id=payload.tcg_id,
                    gems_to_spend=payload.gems_to_spend,
                )
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope="economy:gems:exchange",
            actor_id=actor,
            payload=payload,
            response=response,
            operation=_op,
        )

    @router.post("/webhooks/stripe")
    async def handle_stripe_payment_webhook(
        request: Request,
        stripe_signature: str | None = Header(default=None, alias="Stripe-Signature"),
    ) -> dict[str, Any]:
        raw_body = await request.body()
        try:
            return currency_service.process_signed_stripe_webhook(
                raw_body=raw_body,
                stripe_signature_header=stripe_signature or "",
            )
        except PermissionError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/orders/{order_id}/receipt")
    def get_encrypted_order_receipt(
        order_id: str,
        user_id: str = Query(..., min_length=2, max_length=64),
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
    ) -> dict[str, Any]:
        assert_actor_matches_principal(
            principal, user_id, action_label="consultar recibo cifrado de pago"
        )
        is_admin = bool(principal and "admin" in principal.roles)
        try:
            return currency_service.get_decrypted_order_receipt(
                order_id, requesting_user_id=user_id, is_admin=is_admin
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # ==================== E2: Tiendas Virtuales por TCG y Loadout ====================

    @router.get("/store/{tcg_id}/catalog")
    def get_tcg_virtual_store_catalog(
        tcg_id: str,
        category: str | None = Query(default=None),
        include_global: bool = Query(default=True),
    ) -> dict[str, Any]:
        try:
            return active_store.list_catalog(
                tcg_id, category=category, include_global=include_global
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/store/{tcg_id}/purchase")
    def purchase_item_from_tcg_store(
        tcg_id: str,
        payload: StorePurchaseRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor = assert_actor_matches_principal(
            principal, payload.user_id, action_label="comprar artículo en tienda virtual"
        )

        def _op() -> dict[str, Any]:
            try:
                return active_store.purchase_store_item(
                    user_id=payload.user_id,
                    tcg_id=tcg_id,
                    item_sku=payload.item_sku,
                    pay_with_currency=payload.pay_with_currency,
                    quantity=payload.quantity,
                )
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope=f"economy:store:purchase:{tcg_id}",
            actor_id=actor,
            payload=payload,
            response=response,
            operation=_op,
        )

    @router.get("/cosmetics/{user_id}")
    def get_player_owned_cosmetics_and_loadout(
        user_id: str,
        tcg_id: str | None = Query(default=None),
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
    ) -> dict[str, Any]:
        assert_actor_matches_principal(
            principal, user_id, action_label="consultar inventario cosmético y loadout"
        )
        return active_store.get_user_loadout_and_inventory(user_id, tcg_id=tcg_id)

    @router.post("/cosmetics/{tcg_id}/equip")
    def equip_player_table_accessory(
        tcg_id: Literal["duel_monsters", "pokemon", "magic"],
        payload: EquipCosmeticRequest,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
    ) -> dict[str, Any]:
        assert_actor_matches_principal(
            principal, payload.user_id, action_label="equipar accesorio en mesa de duelo"
        )
        try:
            return active_store.equip_cosmetic_item(
                user_id=payload.user_id,
                tcg_id=tcg_id,
                item_sku=payload.item_sku,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return router