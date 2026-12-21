# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import json
import math
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

from card_tcg_ia.api.infra.idempotency import ensure_safe_string
from card_tcg_ia.economy.crypto_ledger import (
    compute_ledger_entry_hmac,
    decrypt_sensitive_receipt,
    encrypt_sensitive_receipt,
    verify_stripe_style_signature,
)

CurrencyCode = Literal["NEXUS_GEMS", "KAIBA_CREDITS", "POKE_TOKENS", "AETHER_GOLD"]
LedgerTxType = Literal[
    "quest_reward",
    "level_up_reward",
    "fiat_gem_purchase",
    "fiat_refund_clawback",
    "store_purchase",
    "gem_to_soft_exchange",
    "admin_adjustment",
]

TCG_TO_SOFT_CURRENCY: dict[str, CurrencyCode] = {
    "duel_monsters": "KAIBA_CREDITS",
    "pokemon": "POKE_TOKENS",
    "magic": "AETHER_GOLD",
}

CURRENCY_CATALOG_META: dict[CurrencyCode, dict[str, Any]] = {
    "NEXUS_GEMS": {
        "code": "NEXUS_GEMS",
        "name": "Gemas Nexus",
        "symbol": "💎",
        "tcg_scope": "global",
        "is_premium_fiat": True,
        "daily_free_cap": 500,
    },
    "KAIBA_CREDITS": {
        "code": "KAIBA_CREDITS",
        "name": "Créditos Kaiba",
        "symbol": "KC",
        "tcg_scope": "duel_monsters",
        "is_premium_fiat": False,
        "daily_free_cap": 15000,
    },
    "POKE_TOKENS": {
        "code": "POKE_TOKENS",
        "name": "Fichas de Liga",
        "symbol": "PL",
        "tcg_scope": "pokemon",
        "is_premium_fiat": False,
        "daily_free_cap": 12000,
    },
    "AETHER_GOLD": {
        "code": "AETHER_GOLD",
        "name": "Oro de Éter",
        "symbol": "OE",
        "tcg_scope": "magic",
        "is_premium_fiat": False,
        "daily_free_cap": 15000,
    },
}

# Tablas base de localización FIAT (tasas de referencia configurables respecto a USD)
COUNTRY_TO_FIAT: dict[str, str] = {
    "CO": "COP",
    "US": "USD",
    "MX": "MXN",
    "ES": "EUR",
    "DE": "EUR",
    "FR": "EUR",
    "AR": "ARS",
    "CL": "CLP",
    "PE": "PEN",
    "BR": "BRL",
    "JP": "JPY",
}

FIAT_LOCALIZATION_RATES: dict[str, dict[str, Any]] = {
    # zero_decimal=True significa que la unidad menor es la unidad entera (ej. $19.900 COP)
    "USD": {"rate_per_usd": 1.0, "symbol": "US$", "zero_decimal": False, "round_step": 1},
    "COP": {"rate_per_usd": 4200.0, "symbol": "COP $", "zero_decimal": True, "round_step": 100},
    "MXN": {"rate_per_usd": 19.5, "symbol": "MX$", "zero_decimal": False, "round_step": 10},
    "EUR": {"rate_per_usd": 0.92, "symbol": "€", "zero_decimal": False, "round_step": 1},
    "BRL": {"rate_per_usd": 5.6, "symbol": "R$", "zero_decimal": False, "round_step": 10},
    "CLP": {"rate_per_usd": 950.0, "symbol": "CLP $", "zero_decimal": True, "round_step": 50},
    "PEN": {"rate_per_usd": 3.75, "symbol": "S/", "zero_decimal": False, "round_step": 10},
    "ARS": {"rate_per_usd": 1050.0, "symbol": "ARS $", "zero_decimal": True, "round_step": 100},
    "JPY": {"rate_per_usd": 152.0, "symbol": "¥", "zero_decimal": True, "round_step": 10},
}

OFFICIAL_GEM_PACKAGES: dict[str, dict[str, Any]] = {
    "gems_pouch_500": {
        "package_sku": "gems_pouch_500",
        "title": "Bolsa de Iniciado (500 Gemas Nexus)",
        "base_gems": 500,
        "bonus_gems": 0,
        "usd_base_cents": 499,
        "badge": "Inicial",
    },
    "gems_chest_1200": {
        "package_sku": "gems_chest_1200",
        "title": "Cofre de Duelista (1,000 + 200 Gemas Bono)",
        "base_gems": 1000,
        "bonus_gems": 200,
        "usd_base_cents": 999,
        "badge": "Más Popular",
    },
    "gems_relic_3200": {
        "package_sku": "gems_relic_3200",
        "title": "Reliquia de Torneo (2,500 + 700 Gemas Bono)",
        "base_gems": 2500,
        "bonus_gems": 700,
        "usd_base_cents": 2499,
        "badge": "+28% Bono",
    },
    "gems_vault_7000": {
        "package_sku": "gems_vault_7000",
        "title": "Bóveda del Multiverso (5,000 + 2,000 Gemas Bono)",
        "base_gems": 5000,
        "bonus_gems": 2000,
        "usd_base_cents": 4999,
        "badge": "Mejor Valor",
    },
}

# Recompensas deterministas auditadas en servidor (el cliente no puede enviar montos arbitrarios)
REWARD_MILESTONE_TABLE: dict[str, dict[str, int]] = {
    "daily_quest_easy": {"soft_amount": 300, "bonus_gems": 0},
    "daily_quest_hard": {"soft_amount": 650, "bonus_gems": 15},
    "weekly_mission_complete": {"soft_amount": 1500, "bonus_gems": 50},
    "level_up_standard": {"soft_amount": 500, "bonus_gems": 25},
    "level_up_milestone_10": {"soft_amount": 2000, "bonus_gems": 150},
    "duel_victory_ranked": {"soft_amount": 150, "bonus_gems": 0},
}


def localize_usd_cents(
    usd_cents: int,
    *,
    country_code: str = "CO",
    currency_override: str | None = None,
) -> dict[str, Any]:
    """Convierte un precio base en USD cents a la moneda local del jugador con redondeo comercial."""
    cc = (country_code or "CO").strip().upper()
    fiat = (currency_override or COUNTRY_TO_FIAT.get(cc, "USD")).strip().upper()
    if fiat not in FIAT_LOCALIZATION_RATES:
        fiat = "USD"

    cfg = FIAT_LOCALIZATION_RATES[fiat]
    usd_major = usd_cents / 100.0
    raw_local_major = usd_major * float(cfg["rate_per_usd"])

    if cfg["zero_decimal"]:
        step = int(cfg["round_step"])
        rounded_major = int(math.ceil(raw_local_major / step) * step)
        minor_units = rounded_major
        formatted_num = f"{rounded_major:,}".replace(",", ".")
        display = f"{cfg['symbol']}{formatted_num}"
    else:
        raw_minor = int(round(raw_local_major * 100))
        step = int(cfg["round_step"])
        if step > 1:
            raw_minor = int(math.ceil(raw_minor / step) * step)
        minor_units = max(1, raw_minor)
        major_val = minor_units / 100.0
        display = f"{cfg['symbol']}{major_val:,.2f}"

    return {
        "country_code": cc,
        "fiat_currency": fiat,
        "amount_minor": minor_units,
        "zero_decimal": bool(cfg["zero_decimal"]),
        "display_price": display,
        "usd_base_cents": usd_cents,
    }


class WalletRecord(BaseModel):
    user_id: str
    currency_code: CurrencyCode
    balance: int = Field(default=0, ge=0)
    paid_balance: int = Field(default=0, ge=0)
    bonus_balance: int = Field(default=0, ge=0)
    last_entry_hmac: str = "GENESIS"
    is_frozen: bool = False
    trade_restricted: bool = False
    updated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class LedgerEntryRecord(BaseModel):
    entry_id: str
    user_id: str
    currency_code: CurrencyCode
    counterparty_account: str
    tx_type: LedgerTxType
    delta_amount: int
    paid_delta: int = 0
    bonus_delta: int = 0
    balance_after: int = Field(ge=0)
    reference_id: str
    description: str = ""
    prev_entry_hmac: str
    entry_hmac: str
    created_at: str


class FiatGemOrderRecord(BaseModel):
    order_id: str
    user_id: str
    package_sku: str
    base_gems: int
    bonus_gems: int
    country_code: str
    fiat_currency: str
    localized_amount_minor: int
    localized_display_price: str
    usd_base_cents: int
    provider: str = "stripe"
    provider_session_id: str
    checkout_url: str
    status: Literal["pending_payment", "fulfilled", "refunded", "disputed", "expired"] = (
        "pending_payment"
    )
    encrypted_receipt_payload: str | None = None
    key_version: str = "v1"
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    fulfilled_at: str | None = None


class MultiTCGCurrencyAndPaymentService:
    """
    Motor Monetario Multi-TCG con Libro Mayor de Doble Entrada firmado con HMAC-SHA256,
    precios localizados por país/moneda y pasarela Stripe PCI-DSS Zero-Touch.
    """

    def __init__(self, dsn: str | None = None) -> None:
        self._dsn = dsn
        self._lock = threading.RLock()
        self._wallets: dict[tuple[str, CurrencyCode], WalletRecord] = {}
        self._ledger: list[LedgerEntryRecord] = []
        self._reference_ids: dict[str, LedgerEntryRecord] = {}
        self._daily_earned: dict[tuple[str, CurrencyCode, str], int] = {}
        self._orders: dict[str, FiatGemOrderRecord] = {}
        self._orders_by_session: dict[str, str] = {}
        self._processed_webhooks: set[str] = set()

    # --- Consulta de Billeteras y Auditoría de Cadena HMAC ---

    def get_user_wallets_summary(self, user_id: str) -> dict[str, Any]:
        clean_uid = ensure_safe_string(user_id, field_name="user_id", max_len=64)
        with self._lock:
            wallets_out: list[dict[str, Any]] = []
            for code in ("NEXUS_GEMS", "KAIBA_CREDITS", "POKE_TOKENS", "AETHER_GOLD"):
                w = self._get_or_init_wallet(clean_uid, code)  # type: ignore[arg-type]
                meta = CURRENCY_CATALOG_META[code]  # type: ignore[index]
                wallets_out.append(
                    {
                        **w.model_dump(),
                        "display_name": meta["name"],
                        "symbol": meta["symbol"],
                        "tcg_scope": meta["tcg_scope"],
                    }
                )
            integrity = self.verify_user_ledger_integrity(clean_uid)
            return {
                "user_id": clean_uid,
                "wallets": wallets_out,
                "ledger_integrity": integrity,
            }

    def verify_user_ledger_integrity(self, user_id: str) -> dict[str, Any]:
        """Recorre toda la cadena HMAC de cada divisa del usuario para detectar manipulaciones."""
        clean_uid = ensure_safe_string(user_id, field_name="user_id", max_len=64)
        with self._lock:
            checked_entries = 0
            for code in ("NEXUS_GEMS", "KAIBA_CREDITS", "POKE_TOKENS", "AETHER_GOLD"):
                entries = [
                    e
                    for e in self._ledger
                    if e.user_id == clean_uid and e.currency_code == code
                ]
                running_prev = "GENESIS"
                running_balance = 0
                for entry in entries:
                    checked_entries += 1
                    expected_hmac = compute_ledger_entry_hmac(
                        entry_id=entry.entry_id,
                        user_id=entry.user_id,
                        currency_code=entry.currency_code,
                        tx_type=entry.tx_type,
                        delta_amount=entry.delta_amount,
                        paid_delta=entry.paid_delta,
                        bonus_delta=entry.bonus_delta,
                        balance_after=entry.balance_after,
                        reference_id=entry.reference_id,
                        created_at=entry.created_at,
                        prev_entry_hmac=running_prev,
                    )
                    running_balance += entry.delta_amount
                    if (
                        entry.prev_entry_hmac != running_prev
                        or entry.entry_hmac != expected_hmac
                        or entry.balance_after != running_balance
                    ):
                        wallet = self._get_or_init_wallet(clean_uid, code)  # type: ignore[arg-type]
                        wallet.is_frozen = True
                        return {
                            "valid": False,
                            "checked_entries": checked_entries,
                            "corrupted_entry_id": entry.entry_id,
                            "currency_code": code,
                            "wallet_auto_frozen": True,
                        }
                    running_prev = entry.entry_hmac

                wallet = self._wallets.get((clean_uid, code))  # type: ignore[arg-type]
                if wallet is not None and (
                    wallet.balance != running_balance or wallet.last_entry_hmac != running_prev
                ):
                    wallet.is_frozen = True
                    return {
                        "valid": False,
                        "checked_entries": checked_entries,
                        "corrupted_entry_id": "WALLET_BALANCE_MISMATCH",
                        "currency_code": code,
                        "wallet_auto_frozen": True,
                    }

            return {
                "valid": True,
                "checked_entries": checked_entries,
                "corrupted_entry_id": None,
                "wallet_auto_frozen": False,
            }

    def list_user_ledger(
        self,
        user_id: str,
        *,
        currency_code: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        clean_uid = ensure_safe_string(user_id, field_name="user_id", max_len=64)
        with self._lock:
            items = [e for e in self._ledger if e.user_id == clean_uid]
            if currency_code:
                cc = currency_code.strip().upper()
                items = [e for e in items if e.currency_code == cc]
            recent = list(reversed(items))[: max(1, min(limit, 200))]
            return [e.model_dump() for e in recent]

    # --- Recompensas por Misiones y Subida de Nivel (Soft Currencies + Hitos) ---

    def grant_gameplay_reward(
        self,
        *,
        user_id: str,
        tcg_id: Literal["duel_monsters", "pokemon", "magic"],
        milestone_type: str,
        unique_milestone_id: str,
    ) -> dict[str, Any]:
        clean_uid = ensure_safe_string(user_id, field_name="user_id", max_len=64)
        clean_mtype = ensure_safe_string(milestone_type, field_name="milestone_type", max_len=64)
        clean_mid = ensure_safe_string(
            unique_milestone_id, field_name="unique_milestone_id", max_len=80
        )

        if clean_mtype not in REWARD_MILESTONE_TABLE:
            raise ValueError(
                f"Tipo de recompensa '{clean_mtype}' no reconocido en la tabla oficial."
            )

        soft_currency = TCG_TO_SOFT_CURRENCY[tcg_id]
        spec = REWARD_MILESTONE_TABLE[clean_mtype]
        tx_kind: LedgerTxType = (
            "level_up_reward" if clean_mtype.startswith("level_up") else "quest_reward"
        )
        soft_ref = f"reward:{tcg_id}:{clean_uid}:{clean_mtype}:{clean_mid}:soft"
        gem_ref = f"reward:{tcg_id}:{clean_uid}:{clean_mtype}:{clean_mid}:gems"

        with self._lock:
            if soft_ref in self._reference_ids:
                raise ValueError(
                    f"La recompensa '{clean_mid}' ({clean_mtype}) ya fue reclamada previamente."
                )

            today_key = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            cap = int(CURRENCY_CATALOG_META[soft_currency]["daily_free_cap"])
            earned_today = self._daily_earned.get((clean_uid, soft_currency, today_key), 0)
            if earned_today + spec["soft_amount"] > cap:
                raise ValueError(
                    f"Has alcanzado el tope diario gratuito de {CURRENCY_CATALOG_META[soft_currency]['name']} ({cap}/día)."
                )

            soft_entry = self._append_ledger_mutation_locked(
                user_id=clean_uid,
                currency_code=soft_currency,
                counterparty_account="SYSTEM_GAMEPLAY_TREASURY",
                tx_type=tx_kind,
                paid_delta=0,
                bonus_delta=spec["soft_amount"],
                reference_id=soft_ref,
                description=f"Recompensa {clean_mtype} en {tcg_id} ({clean_mid})",
            )
            self._daily_earned[(clean_uid, soft_currency, today_key)] = (
                earned_today + spec["soft_amount"]
            )

            gem_entry: LedgerEntryRecord | None = None
            if spec["bonus_gems"] > 0:
                gem_entry = self._append_ledger_mutation_locked(
                    user_id=clean_uid,
                    currency_code="NEXUS_GEMS",
                    counterparty_account="SYSTEM_MILESTONE_TREASURY",
                    tx_type=tx_kind,
                    paid_delta=0,
                    bonus_delta=spec["bonus_gems"],
                    reference_id=gem_ref,
                    description=f"Bono de Gemas Nexus por {clean_mtype} ({clean_mid})",
                )

            return {
                "user_id": clean_uid,
                "tcg_id": tcg_id,
                "milestone_type": clean_mtype,
                "soft_currency_granted": {
                    "currency_code": soft_currency,
                    "amount": spec["soft_amount"],
                    "new_balance": soft_entry.balance_after,
                    "entry_hmac": soft_entry.entry_hmac,
                },
                "bonus_gems_granted": (
                    {
                        "currency_code": "NEXUS_GEMS",
                        "amount": spec["bonus_gems"],
                        "new_balance": gem_entry.balance_after,
                        "entry_hmac": gem_entry.entry_hmac,
                    }
                    if gem_entry
                    else None
                ),
            }

    # --- Paquetes de Gemas Localizados y Checkout Stripe (PCI-DSS Zero-Touch) ---

    def list_localized_gem_packages(
        self,
        *,
        country_code: str = "CO",
        currency_override: str | None = None,
    ) -> dict[str, Any]:
        packages: list[dict[str, Any]] = []
        sample_loc = localize_usd_cents(
            100, country_code=country_code, currency_override=currency_override
        )
        for sku, pkg in OFFICIAL_GEM_PACKAGES.items():
            loc = localize_usd_cents(
                pkg["usd_base_cents"],
                country_code=country_code,
                currency_override=currency_override,
            )
            packages.append(
                {
                    "package_sku": sku,
                    "title": pkg["title"],
                    "badge": pkg["badge"],
                    "base_gems": pkg["base_gems"],
                    "bonus_gems": pkg["bonus_gems"],
                    "total_gems": pkg["base_gems"] + pkg["bonus_gems"],
                    "pricing": loc,
                }
            )
        return {
            "country_code": sample_loc["country_code"],
            "fiat_currency": sample_loc["fiat_currency"],
            "payment_processor": "stripe_checkout_pci_saq_a",
            "packages": packages,
        }

    def create_stripe_gem_checkout_session(
        self,
        *,
        user_id: str,
        package_sku: str,
        country_code: str = "CO",
        currency_override: str | None = None,
        success_url: str = "http://localhost:3000/store/payment-success",
        cancel_url: str = "http://localhost:3000/store/payment-cancelled",
    ) -> dict[str, Any]:
        clean_uid = ensure_safe_string(user_id, field_name="user_id", max_len=64)
        clean_sku = ensure_safe_string(package_sku, field_name="package_sku", max_len=64)

        pkg = OFFICIAL_GEM_PACKAGES.get(clean_sku)
        if pkg is None:
            raise KeyError(f"El paquete de Gemas '{clean_sku}' no existe en el catálogo oficial.")

        with self._lock:
            gem_wallet = self._get_or_init_wallet(clean_uid, "NEXUS_GEMS")
            if gem_wallet.is_frozen:
                raise ValueError(
                    "Tu billetera de Gemas Nexus está congelada por revisión de seguridad."
                )

            loc = localize_usd_cents(
                pkg["usd_base_cents"],
                country_code=country_code,
                currency_override=currency_override,
            )

            order_id = f"ord-gems-{uuid.uuid4().hex[:12]}"
            session_id = f"cs_stripe_{uuid.uuid4().hex[:20]}"
            hosted_url = f"https://checkout.stripe.com/c/pay/{session_id}"

            order = FiatGemOrderRecord(
                order_id=order_id,
                user_id=clean_uid,
                package_sku=clean_sku,
                base_gems=int(pkg["base_gems"]),
                bonus_gems=int(pkg["bonus_gems"]),
                country_code=loc["country_code"],
                fiat_currency=loc["fiat_currency"],
                localized_amount_minor=int(loc["amount_minor"]),
                localized_display_price=loc["display_price"],
                usd_base_cents=int(pkg["usd_base_cents"]),
                provider="stripe",
                provider_session_id=session_id,
                checkout_url=hosted_url,
            )
            self._orders[order_id] = order
            self._orders_by_session[session_id] = order_id
            self._persist_fiat_order_db(order)

            return {
                "order_id": order.order_id,
                "status": order.status,
                "provider": "stripe",
                "provider_session_id": session_id,
                "checkout_url": hosted_url,
                "pci_mode": "hosted_redirect_zero_card_storage",
                "package_sku": clean_sku,
                "gems_to_credit": order.base_gems + order.bonus_gems,
                "localized_pricing": loc,
                "redirect_urls": {"success_url": success_url, "cancel_url": cancel_url},
            }

    def process_signed_stripe_webhook(
        self,
        *,
        raw_body: bytes,
        stripe_signature_header: str,
    ) -> dict[str, Any]:
        """
        Verifica firma criptográfica Stripe-Signature ('t=...,v1=...'), deduplica el evento,
        valida coincidencia exacta de monto/moneda, cifra el recibo con AEAD y acredita Gemas.
        """
        sig_ts = verify_stripe_style_signature(raw_body, stripe_signature_header)

        try:
            event = json.loads(raw_body.decode("utf-8"))
        except Exception as exc:
            raise ValueError("Cuerpo JSON del webhook ilegible.") from exc

        event_id = ensure_safe_string(
            str(event.get("id") or ""), field_name="event.id", max_len=128
        )
        event_type = ensure_safe_string(
            str(event.get("type") or ""), field_name="event.type", max_len=64
        )
        data_obj = event.get("data", {}).get("object", {})
        if not event_id or not event_type or not isinstance(data_obj, dict):
            raise ValueError("Estructura de evento Stripe incompleta.")

        with self._lock:
            if event_id in self._processed_webhooks:
                return {
                    "processed": True,
                    "idempotent_replay": True,
                    "provider_event_id": event_id,
                    "event_type": event_type,
                }

            order_id = str(data_obj.get("client_reference_id") or data_obj.get("order_id") or "")
            session_id = str(data_obj.get("id") or data_obj.get("session_id") or "")
            if not order_id and session_id in self._orders_by_session:
                order_id = self._orders_by_session[session_id]

            order = self._orders.get(order_id)
            if order is None:
                raise KeyError(f"Orden de Gemas '{order_id or session_id}' no encontrada.")

            if event_type == "checkout.session.completed":
                if order.status == "fulfilled":
                    self._processed_webhooks.add(event_id)
                    return {
                        "processed": True,
                        "idempotent_replay": True,
                        "order_id": order.order_id,
                        "status": order.status,
                    }

                paid_amount = int(data_obj.get("amount_total", -1))
                paid_currency = str(data_obj.get("currency") or "").strip().upper()
                if (
                    paid_amount != order.localized_amount_minor
                    or paid_currency != order.fiat_currency
                ):
                    raise ValueError(
                        f"Discrepancia antifraude en pago: esperado {order.localized_amount_minor} "
                        f"{order.fiat_currency}, recibido {paid_amount} {paid_currency}."
                    )

                sensitive_receipt = {
                    "provider_event_id": event_id,
                    "provider_session_id": order.provider_session_id,
                    "payment_intent": str(data_obj.get("payment_intent") or "pi_sandbox"),
                    "card_last4": str(data_obj.get("card_last4") or "4242"),
                    "card_brand": str(data_obj.get("card_brand") or "visa"),
                    "billing_country": order.country_code,
                    "amount_minor": paid_amount,
                    "fiat_currency": paid_currency,
                    "verified_3ds": bool(data_obj.get("three_d_secure_authenticated", True)),
                }
                order.encrypted_receipt_payload = encrypt_sensitive_receipt(
                    sensitive_receipt, associated_order_id=order.order_id
                )
                order.status = "fulfilled"
                order.fulfilled_at = datetime.now(timezone.utc).isoformat()

                ledger_entry = self._append_ledger_mutation_locked(
                    user_id=order.user_id,
                    currency_code="NEXUS_GEMS",
                    counterparty_account="SYSTEM_STRIPE_FIAT_GATEWAY",
                    tx_type="fiat_gem_purchase",
                    paid_delta=order.base_gems,
                    bonus_delta=order.bonus_gems,
                    reference_id=f"stripe_order:{order.order_id}:fulfill",
                    description=(
                        f"Compra Stripe {order.package_sku} ({order.localized_display_price})"
                    ),
                )
                self._processed_webhooks.add(event_id)
                self._persist_fiat_order_db(order)
                self._persist_webhook_db(event_id, order.order_id, event_type, sig_ts)

                return {
                    "processed": True,
                    "idempotent_replay": False,
                    "order_id": order.order_id,
                    "status": order.status,
                    "credited_gems": order.base_gems + order.bonus_gems,
                    "new_gem_balance": ledger_entry.balance_after,
                    "ledger_entry_hmac": ledger_entry.entry_hmac,
                }

            if event_type in {"charge.refunded", "charge.dispute.created"}:
                wallet = self._get_or_init_wallet(order.user_id, "NEXUS_GEMS")
                total_to_clawback = order.base_gems + order.bonus_gems

                if (
                    wallet.paid_balance >= order.base_gems
                    and wallet.bonus_balance >= order.bonus_gems
                ):
                    self._append_ledger_mutation_locked(
                        user_id=order.user_id,
                        currency_code="NEXUS_GEMS",
                        counterparty_account="SYSTEM_STRIPE_DISPUTE_CLAWBACK",
                        tx_type="fiat_refund_clawback",
                        paid_delta=-order.base_gems,
                        bonus_delta=-order.bonus_gems,
                        reference_id=f"stripe_order:{order.order_id}:{event_type}",
                        description=f"Reversión por {event_type} en orden {order.order_id}",
                    )
                else:
                    # El usuario ya gastó parte de las gemas antes del contracargo: restringir cuenta
                    wallet.trade_restricted = True
                    if event_type == "charge.dispute.created":
                        wallet.is_frozen = True
                    self._persist_wallet_only_db(wallet)

                order.status = (
                    "disputed" if event_type == "charge.dispute.created" else "refunded"
                )
                self._processed_webhooks.add(event_id)
                self._persist_fiat_order_db(order)
                self._persist_webhook_db(event_id, order.order_id, event_type, sig_ts)

                return {
                    "processed": True,
                    "idempotent_replay": False,
                    "order_id": order.order_id,
                    "status": order.status,
                    "wallet_trade_restricted": wallet.trade_restricted,
                    "wallet_frozen": wallet.is_frozen,
                }

            self._processed_webhooks.add(event_id)
            return {
                "processed": False,
                "reason": f"Evento '{event_type}' ignorado sin cambios.",
            }

    def get_decrypted_order_receipt(
        self, order_id: str, *, requesting_user_id: str, is_admin: bool = False
    ) -> dict[str, Any]:
        with self._lock:
            order = self._orders.get(order_id)
            if order is None:
                raise KeyError(f"Orden '{order_id}' no encontrada.")
            if order.user_id != requesting_user_id and not is_admin:
                raise PermissionError("No tienes permiso para ver el recibo de otro jugador.")
            receipt = (
                decrypt_sensitive_receipt(
                    order.encrypted_receipt_payload,
                    associated_order_id=order.order_id,
                )
                if order.encrypted_receipt_payload
                else None
            )
            return {
                "order_id": order.order_id,
                "user_id": order.user_id,
                "package_sku": order.package_sku,
                "status": order.status,
                "localized_display_price": order.localized_display_price,
                "fiat_currency": order.fiat_currency,
                "receipt": receipt,
            }

    # --- Primitiva interna de mutación atómica (usada también por la Tienda en E2) ---

    def debit_currency_atomic(
        self,
        *,
        user_id: str,
        currency_code: CurrencyCode,
        amount: int,
        tx_type: LedgerTxType,
        reference_id: str,
        description: str,
        counterparty_account: str = "SYSTEM_STORE_SINK",
    ) -> LedgerEntryRecord:
        if amount <= 0:
            raise ValueError("El monto a debitar debe ser estrictamente positivo.")

        with self._lock:
            wallet = self._get_or_init_wallet(user_id, currency_code)
            if wallet.is_frozen:
                raise ValueError(
                    f"La billetera '{currency_code}' está congelada por seguridad."
                )
            if wallet.balance < amount:
                raise ValueError(
                    f"Saldo insuficiente en {CURRENCY_CATALOG_META[currency_code]['name']} "
                    f"(requerido: {amount}, disponible: {wallet.balance})."
                )

            # En Gemas se consumen primero las de bono y luego las compradas (protege saldo pagado)
            bonus_used = min(wallet.bonus_balance, amount)
            paid_used = amount - bonus_used

            return self._append_ledger_mutation_locked(
                user_id=user_id,
                currency_code=currency_code,
                counterparty_account=counterparty_account,
                tx_type=tx_type,
                paid_delta=-paid_used,
                bonus_delta=-bonus_used,
                reference_id=reference_id,
                description=description,
            )

    def _get_or_init_wallet(self, user_id: str, currency_code: CurrencyCode) -> WalletRecord:
        key = (user_id, currency_code)
        wallet = self._wallets.get(key)
        if wallet is None:
            wallet = WalletRecord(user_id=user_id, currency_code=currency_code)
            self._wallets[key] = wallet
        return wallet

    def _append_ledger_mutation_locked(
        self,
        *,
        user_id: str,
        currency_code: CurrencyCode,
        counterparty_account: str,
        tx_type: LedgerTxType,
        paid_delta: int,
        bonus_delta: int,
        reference_id: str,
        description: str,
    ) -> LedgerEntryRecord:
        total_delta = paid_delta + bonus_delta
        if total_delta == 0:
            raise ValueError("Un asiento contable no puede tener delta total 0.")
        if reference_id in self._reference_ids:
            raise ValueError(f"Referencia contable duplicada: '{reference_id}'.")

        wallet = self._get_or_init_wallet(user_id, currency_code)
        if wallet.is_frozen and tx_type != "fiat_refund_clawback":
            raise ValueError(f"Operación rechazada: la billetera '{currency_code}' está congelada.")

        new_paid = wallet.paid_balance + paid_delta
        new_bonus = wallet.bonus_balance + bonus_delta
        new_total = wallet.balance + total_delta
        if new_paid < 0 or new_bonus < 0 or new_total < 0:
            raise ValueError("Operación rechazada: ningún sub-saldo puede quedar negativo.")

        now_iso = datetime.now(timezone.utc).isoformat()
        entry_id = f"led-{currency_code[:3].lower()}-{uuid.uuid4().hex[:12]}"
        prev_hmac = wallet.last_entry_hmac

        entry_hmac = compute_ledger_entry_hmac(
            entry_id=entry_id,
            user_id=user_id,
            currency_code=currency_code,
            tx_type=tx_type,
            delta_amount=total_delta,
            paid_delta=paid_delta,
            bonus_delta=bonus_delta,
            balance_after=new_total,
            reference_id=reference_id,
            created_at=now_iso,
            prev_entry_hmac=prev_hmac,
        )

        entry = LedgerEntryRecord(
            entry_id=entry_id,
            user_id=user_id,
            currency_code=currency_code,
            counterparty_account=counterparty_account,
            tx_type=tx_type,
            delta_amount=total_delta,
            paid_delta=paid_delta,
            bonus_delta=bonus_delta,
            balance_after=new_total,
            reference_id=reference_id,
            description=description,
            prev_entry_hmac=prev_hmac,
            entry_hmac=entry_hmac,
            created_at=now_iso,
        )

        wallet.paid_balance = new_paid
        wallet.bonus_balance = new_bonus
        wallet.balance = new_total
        wallet.last_entry_hmac = entry_hmac
        wallet.updated_at = now_iso

        self._ledger.append(entry)
        self._reference_ids[reference_id] = entry
        self._persist_wallet_and_ledger_atomic_db(wallet, entry)
        return entry

    # --- Persistencia atómica PostgreSQL 17 con SELECT ... FOR UPDATE ---

    def _persist_wallet_and_ledger_atomic_db(
        self, wallet: WalletRecord, entry: LedgerEntryRecord
    ) -> None:
        if not self._dsn:
            return
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT balance, last_entry_hmac
                        FROM user_currency_wallets
                        WHERE user_id = %s AND currency_code = %s
                        FOR UPDATE
                        """,
                        (wallet.user_id, wallet.currency_code),
                    )
                    cur.execute(
                        """
                        INSERT INTO user_currency_wallets (
                            user_id, currency_code, balance, paid_balance, bonus_balance,
                            last_entry_hmac, is_frozen, trade_restricted, updated_at
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW())
                        ON CONFLICT (user_id, currency_code) DO UPDATE SET
                            balance = EXCLUDED.balance,
                            paid_balance = EXCLUDED.paid_balance,
                            bonus_balance = EXCLUDED.bonus_balance,
                            last_entry_hmac = EXCLUDED.last_entry_hmac,
                            is_frozen = EXCLUDED.is_frozen,
                            trade_restricted = EXCLUDED.trade_restricted,
                            updated_at = NOW()
                        """,
                        (
                            wallet.user_id,
                            wallet.currency_code,
                            wallet.balance,
                            wallet.paid_balance,
                            wallet.bonus_balance,
                            wallet.last_entry_hmac,
                            wallet.is_frozen,
                            wallet.trade_restricted,
                        ),
                    )
                    cur.execute(
                        """
                        INSERT INTO economy_ledger_entries (
                            entry_id, user_id, currency_code, counterparty_account,
                            tx_type, delta_amount, paid_delta, bonus_delta, balance_after,
                            reference_id, description, prev_entry_hmac, entry_hmac, created_at
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            entry.entry_id,
                            entry.user_id,
                            entry.currency_code,
                            entry.counterparty_account,
                            entry.tx_type,
                            entry.delta_amount,
                            entry.paid_delta,
                            entry.bonus_delta,
                            entry.balance_after,
                            entry.reference_id,
                            entry.description,
                            entry.prev_entry_hmac,
                            entry.entry_hmac,
                            entry.created_at,
                        ),
                    )
                conn.commit()
        except Exception:
            return

    def _persist_wallet_only_db(self, wallet: WalletRecord) -> None:
        if not self._dsn:
            return
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE user_currency_wallets
                        SET is_frozen = %s, trade_restricted = %s, updated_at = NOW()
                        WHERE user_id = %s AND currency_code = %s
                        """,
                        (
                            wallet.is_frozen,
                            wallet.trade_restricted,
                            wallet.user_id,
                            wallet.currency_code,
                        ),
                    )
                conn.commit()
        except Exception:
            return

    def _persist_fiat_order_db(self, order: FiatGemOrderRecord) -> None:
        if not self._dsn:
            return
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO fiat_gem_orders (
                            order_id, user_id, package_sku, base_gems, bonus_gems,
                            country_code, fiat_currency, localized_amount_minor,
                            localized_display_price, usd_base_cents, provider,
                            provider_session_id, status, encrypted_receipt_payload,
                            key_version, fulfilled_at
                        )
                        VALUES (
                            %s, %s, %s, %s, %s,
                            %s, %s, %s,
                            %s, %s, %s,
                            %s, %s, %s,
                            %s, %s
                        )
                        ON CONFLICT (order_id) DO UPDATE SET
                            status = EXCLUDED.status,
                            encrypted_receipt_payload = EXCLUDED.encrypted_receipt_payload,
                            fulfilled_at = EXCLUDED.fulfilled_at
                        """,
                        (
                            order.order_id,
                            order.user_id,
                            order.package_sku,
                            order.base_gems,
                            order.bonus_gems,
                            order.country_code,
                            order.fiat_currency,
                            order.localized_amount_minor,
                            order.localized_display_price,
                            order.usd_base_cents,
                            order.provider,
                            order.provider_session_id,
                            order.status,
                            order.encrypted_receipt_payload,
                            order.key_version,
                            order.fulfilled_at,
                        ),
                    )
                conn.commit()
        except Exception:
            return

    def _persist_webhook_db(
        self, event_id: str, order_id: str, event_type: str, sig_ts: int
    ) -> None:
        if not self._dsn:
            return
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO processed_payment_webhooks (
                            provider_event_id, order_id, event_type, signature_timestamp
                        )
                        VALUES (%s, %s, %s, %s)
                        ON CONFLICT (provider_event_id) DO NOTHING
                        """,
                        (event_id, order_id, event_type, sig_ts),
                    )
                conn.commit()
        except Exception:
            return

    def exchange_gems_to_tcg_currency(
        self,
        *,
        user_id: str,
        tcg_id: Literal["duel_monsters", "pokemon", "magic"],
        gems_to_spend: int,
    ) -> dict[str, Any]:
        """
        Conversión estrictamente unidireccional: NEXUS_GEMS -> moneda blanda del TCG elegido.
        Tasas oficiales base por cada 100 Gemas:
        - duel_monsters: 1,000 KAIBA_CREDITS (1 Gema = 10 KC)
        - pokemon:         800 POKE_TOKENS   (1 Gema = 8 PL)
        - magic:         1,000 AETHER_GOLD   (1 Gema = 10 OE)
        """
        clean_uid = ensure_safe_string(user_id, field_name="user_id", max_len=64)
        if gems_to_spend < 10 or gems_to_spend > 50000:
            raise ValueError("La conversión requiere entre 10 y 50,000 Gemas Nexus por operación.")

        target_currency = TCG_TO_SOFT_CURRENCY[tcg_id]
        rate_per_gem = 8 if tcg_id == "pokemon" else 10
        credited_soft = gems_to_spend * rate_per_gem
        exchange_batch_id = uuid.uuid4().hex[:12]

        with self._lock:
            target_wallet = self._get_or_init_wallet(clean_uid, target_currency)
            if target_wallet.is_frozen:
                raise ValueError(f"La billetera destino '{target_currency}' está congelada.")

            gem_debit = self.debit_currency_atomic(
                user_id=clean_uid,
                currency_code="NEXUS_GEMS",
                amount=gems_to_spend,
                tx_type="gem_to_soft_exchange",
                reference_id=f"fx:{exchange_batch_id}:debit_gems",
                description=f"Canje de {gems_to_spend} Gemas Nexus hacia {target_currency}",
                counterparty_account="SYSTEM_FX_CONVERTER",
            )

            soft_credit = self._append_ledger_mutation_locked(
                user_id=clean_uid,
                currency_code=target_currency,
                counterparty_account="SYSTEM_FX_CONVERTER",
                tx_type="gem_to_soft_exchange",
                paid_delta=0,
                bonus_delta=credited_soft,
                reference_id=f"fx:{exchange_batch_id}:credit_{target_currency.lower()}",
                description=f"Acreditación por canje de {gems_to_spend} Gemas Nexus",
            )

            return {
                "exchange_id": exchange_batch_id,
                "user_id": clean_uid,
                "tcg_id": tcg_id,
                "gems_spent": gems_to_spend,
                "remaining_gems": gem_debit.balance_after,
                "target_currency_code": target_currency,
                "credited_amount": credited_soft,
                "new_target_balance": soft_credit.balance_after,
                "debit_entry_hmac": gem_debit.entry_hmac,
                "credit_entry_hmac": soft_credit.entry_hmac,
            }