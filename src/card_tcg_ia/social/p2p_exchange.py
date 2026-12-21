# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import json
import threading
import uuid
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

from card_tcg_ia.api.infra.idempotency import (
    MAX_BUNDLE_DISTINCT_ITEMS,
    MAX_DECK_PAYLOAD_CARDS,
    ensure_safe_card_list,
    ensure_safe_string,
)

SupportedExchangeTCG = Literal["duel_monsters", "pokemon", "magic", "generic"]
TradeOfferStatus = Literal["pending", "accepted", "cancelled", "rejected", "expired"]
DeckLoanStatus = Literal["active", "returned", "revoked", "expired"]

ALLOWED_LOAN_CONTEXTS = {"friendly", "private_room", "casual_ai"}

RARITY_WEIGHTS: dict[str, int] = {
    "common": 1,
    "uncommon": 2,
    "rare": 4,
    "super_rare": 8,
    "holo_rare": 8,
    "ultra_rare": 16,
    "mythic": 16,
    "illustration_rare": 16,
    "secret_rare": 24,
}


class CardBundleItem(BaseModel):
    card_id: str = Field(min_length=1, max_length=120)
    quantity: int = Field(ge=1, le=99)
    rarity: str = Field(default="common", max_length=32)


class InventoryEntry(BaseModel):
    user_id: str
    tcg_id: SupportedExchangeTCG
    card_id: str
    rarity: str = "common"
    owned_qty: int = Field(default=0, ge=0)
    locked_qty: int = Field(default=0, ge=0)

    @property
    def available_qty(self) -> int:
        return max(0, self.owned_qty - self.locked_qty)


class TradeOffer(BaseModel):
    offer_id: str
    tcg_id: SupportedExchangeTCG
    proposer_user_id: str
    recipient_user_id: str
    offered_cards: list[CardBundleItem]
    requested_cards: list[CardBundleItem]
    enforce_rarity_parity: bool = True
    status: TradeOfferStatus = "pending"
    note: str = ""
    created_at: str
    expires_at: str
    resolved_at: str | None = None


class DeckLoanRecord(BaseModel):
    loan_id: str
    tcg_id: SupportedExchangeTCG
    owner_user_id: str
    borrower_user_id: str
    deck_name: str
    deck_cards: list[str]
    allowed_contexts: list[str] = Field(
        default_factory=lambda: ["friendly", "private_room", "casual_ai"]
    )
    duration_hours: int = Field(ge=1, le=168)
    status: DeckLoanStatus = "active"
    loaned_at: str
    expires_at: str
    ended_at: str | None = None


def _utc_now(override_iso: str | None = None) -> datetime:
    if override_iso:
        parsed = datetime.fromisoformat(override_iso.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc)


def _rarity_score(rarity: str) -> int:
    return RARITY_WEIGHTS.get(rarity.strip().lower(), 1)


class P2PExchangeService:
    """
    Motor Multi-TCG de intercambio P2P con Escrow y préstamo temporal de mazos.
    Protegido contra condiciones de carrera mediante RLock y transacciones PostgreSQL 17 FOR UPDATE.
    """

    def __init__(self, dsn: str | None = None) -> None:
        self._dsn = dsn
        self._lock = threading.RLock()
        self._inventories: dict[tuple[str, str, str], InventoryEntry] = {}
        self._offers: dict[str, TradeOffer] = {}
        self._loans: dict[str, DeckLoanRecord] = {}

    # --- Inventario y disponibilidad ---

    def upsert_inventory(
        self,
        *,
        user_id: str,
        tcg_id: SupportedExchangeTCG,
        cards: list[CardBundleItem],
    ) -> list[dict[str, Any]]:
        clean_user = ensure_safe_string(user_id, field_name="user_id", max_len=64)
        if len(cards) > MAX_BUNDLE_DISTINCT_ITEMS:
            raise ValueError(
                f"No se pueden actualizar más de {MAX_BUNDLE_DISTINCT_ITEMS} entradas distintas por lote."
            )

        with self._lock:
            updated: list[InventoryEntry] = []
            for item in cards:
                clean_cid = ensure_safe_string(item.card_id, field_name="card_id", max_len=120)
                clean_rarity = ensure_safe_string(item.rarity, field_name="rarity", max_len=32).lower()
                key = (clean_user, tcg_id, clean_cid)
                existing = self._inventories.get(key)
                locked = existing.locked_qty if existing else 0
                if item.quantity < locked:
                    raise ValueError(
                        f"No puedes fijar '{clean_cid}' en {item.quantity} copias porque "
                        f"tienes {locked} bloqueadas en escrow o préstamo activo."
                    )
                entry = InventoryEntry(
                    user_id=clean_user,
                    tcg_id=tcg_id,
                    card_id=clean_cid,
                    rarity=clean_rarity,
                    owned_qty=item.quantity,
                    locked_qty=locked,
                )
                self._inventories[key] = entry
                updated.append(entry)

            self._persist_entries_atomic_db(updated)
            return [self._serialize_inventory(e) for e in updated]

    def list_user_inventory(self, user_id: str, tcg_id: str) -> list[dict[str, Any]]:
        key_tcg = tcg_id.strip().lower()
        with self._lock:
            entries = [
                self._serialize_inventory(e)
                for (uid, tid, _), e in self._inventories.items()
                if uid == user_id and tid == key_tcg and e.owned_qty > 0
            ]
        return sorted(entries, key=lambda x: x["card_id"])

    # --- Intercambio P2P con Escrow ---

    def create_trade_offer(
        self,
        *,
        tcg_id: SupportedExchangeTCG,
        proposer_user_id: str,
        recipient_user_id: str,
        offered_cards: list[CardBundleItem],
        requested_cards: list[CardBundleItem],
        enforce_rarity_parity: bool = True,
        expires_in_hours: int = 48,
        note: str = "",
    ) -> TradeOffer:
        clean_prop = ensure_safe_string(proposer_user_id, field_name="proposer_user_id", max_len=64)
        clean_rec = ensure_safe_string(recipient_user_id, field_name="recipient_user_id", max_len=64)
        clean_note = ensure_safe_string(note, field_name="note", max_len=240)

        if clean_prop == clean_rec:
            raise ValueError("No puedes enviarte una oferta de intercambio a ti mismo.")
        if not offered_cards or not requested_cards:
            raise ValueError("La oferta debe incluir cartas ofrecidas y cartas solicitadas.")
        if (
            len(offered_cards) > MAX_BUNDLE_DISTINCT_ITEMS
            or len(requested_cards) > MAX_BUNDLE_DISTINCT_ITEMS
        ):
            raise ValueError(
                f"Cada lado de la oferta admite hasta {MAX_BUNDLE_DISTINCT_ITEMS} entradas."
            )
        if not (1 <= expires_in_hours <= 168):
            raise ValueError("expires_in_hours debe estar entre 1 y 168 horas.")

        with self._lock:
            self.sweep_expired()

            offered_merged = self._consolidate_bundle(offered_cards)
            requested_merged = self._consolidate_bundle(requested_cards)

            resolved_offered: list[CardBundleItem] = []
            for item in offered_merged:
                inv = self._inventories.get((clean_prop, tcg_id, item.card_id))
                if inv is None or inv.available_qty < item.quantity:
                    avail = inv.available_qty if inv else 0
                    raise ValueError(
                        f"Copias disponibles insuficientes para '{item.card_id}' "
                        f"(requeridas: {item.quantity}, libres: {avail})."
                    )
                resolved_offered.append(
                    CardBundleItem(
                        card_id=item.card_id,
                        quantity=item.quantity,
                        rarity=inv.rarity,
                    )
                )

            resolved_requested: list[CardBundleItem] = []
            for item in requested_merged:
                rec_inv = self._inventories.get((clean_rec, tcg_id, item.card_id))
                actual_rarity = rec_inv.rarity if rec_inv is not None else item.rarity.strip().lower()
                resolved_requested.append(
                    CardBundleItem(
                        card_id=item.card_id,
                        quantity=item.quantity,
                        rarity=actual_rarity,
                    )
                )

            if enforce_rarity_parity:
                self._validate_rarity_parity(resolved_offered, resolved_requested)

            locked_entries: list[InventoryEntry] = []
            for item in resolved_offered:
                inv = self._inventories[(clean_prop, tcg_id, item.card_id)]
                inv.locked_qty += item.quantity
                locked_entries.append(inv)

            now = _utc_now()
            offer = TradeOffer(
                offer_id=f"trd-{tcg_id}-{uuid.uuid4().hex[:8]}",
                tcg_id=tcg_id,
                proposer_user_id=clean_prop,
                recipient_user_id=clean_rec,
                offered_cards=resolved_offered,
                requested_cards=resolved_requested,
                enforce_rarity_parity=enforce_rarity_parity,
                status="pending",
                note=clean_note,
                created_at=now.isoformat(),
                expires_at=(now + timedelta(hours=expires_in_hours)).isoformat(),
            )
            self._offers[offer.offer_id] = offer
            self._persist_offer_and_entries_atomic_db(offer, locked_entries)
            return offer

    def accept_trade_offer(
        self,
        offer_id: str,
        *,
        acting_user_id: str,
        as_of_iso: str | None = None,
    ) -> TradeOffer:
        clean_actor = ensure_safe_string(acting_user_id, field_name="acting_user_id", max_len=64)

        with self._lock:
            self.sweep_expired(as_of_iso=as_of_iso)
            offer = self._offers.get(offer_id)
            if offer is None:
                raise KeyError(f"Oferta '{offer_id}' no encontrada.")
            if offer.status != "pending":
                raise ValueError(f"La oferta no puede aceptarse en estado '{offer.status}'.")
            if clean_actor != offer.recipient_user_id:
                raise ValueError("Solo el destinatario de la oferta puede aceptarla.")

            for req in offer.requested_cards:
                rec_inv = self._inventories.get(
                    (offer.recipient_user_id, offer.tcg_id, req.card_id)
                )
                if rec_inv is None or rec_inv.available_qty < req.quantity:
                    avail = rec_inv.available_qty if rec_inv else 0
                    raise ValueError(
                        f"El destinatario no tiene copias libres suficientes de '{req.card_id}' "
                        f"(requeridas: {req.quantity}, libres: {avail})."
                    )

            if offer.enforce_rarity_parity:
                refreshed_req = [
                    CardBundleItem(
                        card_id=r.card_id,
                        quantity=r.quantity,
                        rarity=self._inventories[
                            (offer.recipient_user_id, offer.tcg_id, r.card_id)
                        ].rarity,
                    )
                    for r in offer.requested_cards
                ]
                self._validate_rarity_parity(offer.offered_cards, refreshed_req)

            touched_map: dict[tuple[str, str, str], InventoryEntry] = {}

            for off in offer.offered_cards:
                prop_key = (offer.proposer_user_id, offer.tcg_id, off.card_id)
                prop_inv = self._inventories[prop_key]
                prop_inv.locked_qty -= off.quantity
                prop_inv.owned_qty -= off.quantity
                touched_map[prop_key] = prop_inv

                rec_key = (offer.recipient_user_id, offer.tcg_id, off.card_id)
                rec_inv = self._inventories.get(rec_key)
                if rec_inv is None:
                    rec_inv = InventoryEntry(
                        user_id=offer.recipient_user_id,
                        tcg_id=offer.tcg_id,
                        card_id=off.card_id,
                        rarity=off.rarity,
                        owned_qty=0,
                        locked_qty=0,
                    )
                    self._inventories[rec_key] = rec_inv
                rec_inv.owned_qty += off.quantity
                touched_map[rec_key] = rec_inv

            for req in offer.requested_cards:
                rec_key = (offer.recipient_user_id, offer.tcg_id, req.card_id)
                rec_inv = self._inventories[rec_key]
                actual_rarity = rec_inv.rarity
                rec_inv.owned_qty -= req.quantity
                touched_map[rec_key] = rec_inv

                prop_key = (offer.proposer_user_id, offer.tcg_id, req.card_id)
                prop_inv = self._inventories.get(prop_key)
                if prop_inv is None:
                    prop_inv = InventoryEntry(
                        user_id=offer.proposer_user_id,
                        tcg_id=offer.tcg_id,
                        card_id=req.card_id,
                        rarity=actual_rarity,
                        owned_qty=0,
                        locked_qty=0,
                    )
                    self._inventories[prop_key] = prop_inv
                prop_inv.owned_qty += req.quantity
                touched_map[prop_key] = prop_inv

            offer.status = "accepted"
            offer.resolved_at = _utc_now(as_of_iso).isoformat()

            ordered_entries = [touched_map[k] for k in sorted(touched_map.keys())]
            self._persist_offer_and_entries_atomic_db(offer, ordered_entries)
            return offer

    def cancel_or_reject_trade_offer(
        self,
        offer_id: str,
        *,
        acting_user_id: str,
        action: Literal["cancel", "reject"],
    ) -> TradeOffer:
        clean_actor = ensure_safe_string(acting_user_id, field_name="acting_user_id", max_len=64)

        with self._lock:
            self.sweep_expired()
            offer = self._offers.get(offer_id)
            if offer is None:
                raise KeyError(f"Oferta '{offer_id}' no encontrada.")
            if offer.status != "pending":
                raise ValueError(f"La oferta ya se encuentra en estado '{offer.status}'.")

            if action == "cancel" and clean_actor != offer.proposer_user_id:
                raise ValueError("Solo quien propuso la oferta puede cancelarla.")
            if action == "reject" and clean_actor != offer.recipient_user_id:
                raise ValueError("Solo el destinatario puede rechazar la oferta.")

            released_entries = self._release_offer_escrow_in_mem(offer)
            offer.status = "cancelled" if action == "cancel" else "rejected"
            offer.resolved_at = _utc_now().isoformat()
            self._persist_offer_and_entries_atomic_db(offer, released_entries)
            return offer

    def list_trade_offers(
        self,
        *,
        user_id: str | None = None,
        tcg_id: str | None = None,
        status: str | None = None,
    ) -> list[TradeOffer]:
        with self._lock:
            self.sweep_expired()
            items = list(self._offers.values())
        if user_id:
            items = [
                o for o in items if user_id in {o.proposer_user_id, o.recipient_user_id}
            ]
        if tcg_id:
            key = tcg_id.strip().lower()
            items = [o for o in items if o.tcg_id == key]
        if status:
            st = status.strip().lower()
            items = [o for o in items if o.status == st]
        return sorted(items, key=lambda o: o.created_at)

    # --- Préstamo temporal de mazos (Deck Lending) ---

    def create_deck_loan(
        self,
        *,
        tcg_id: SupportedExchangeTCG,
        owner_user_id: str,
        borrower_user_id: str,
        deck_name: str,
        deck_cards: list[str],
        duration_hours: int = 48,
        allowed_contexts: list[str] | None = None,
    ) -> DeckLoanRecord:
        clean_owner = ensure_safe_string(owner_user_id, field_name="owner_user_id", max_len=64)
        clean_borrower = ensure_safe_string(
            borrower_user_id, field_name="borrower_user_id", max_len=64
        )
        clean_deck_name = ensure_safe_string(deck_name, field_name="deck_name", max_len=120)
        clean_cards = ensure_safe_card_list(
            deck_cards, field_name="deck_cards", max_items=MAX_DECK_PAYLOAD_CARDS
        )

        if clean_owner == clean_borrower:
            raise ValueError("No puedes prestarte un mazo a ti mismo.")
        if not clean_cards:
            raise ValueError("El mazo a prestar no puede estar vacío.")
        if not (1 <= duration_hours <= 168):
            raise ValueError("La duración del préstamo debe estar entre 1 y 168 horas.")

        contexts = [
            ensure_safe_string(c, field_name="allowed_context", max_len=32).lower()
            for c in (allowed_contexts or ["friendly", "private_room", "casual_ai"])
        ]
        invalid_ctx = [c for c in contexts if c not in ALLOWED_LOAN_CONTEXTS]
        if invalid_ctx:
            raise ValueError(
                f"Los mazos prestados solo se permiten en modos amistosos/privados; "
                f"contextos no permitidos: {invalid_ctx}."
            )

        with self._lock:
            self.sweep_expired()

            needed_counts = Counter(clean_cards)
            for card_id, qty in needed_counts.items():
                inv = self._inventories.get((clean_owner, tcg_id, card_id))
                if inv is None or inv.available_qty < qty:
                    avail = inv.available_qty if inv else 0
                    raise ValueError(
                        f"No tienes suficientes copias libres de '{card_id}' para prestar el mazo "
                        f"(requeridas: {qty}, libres: {avail})."
                    )

            locked_entries: list[InventoryEntry] = []
            for card_id in sorted(needed_counts.keys()):
                inv = self._inventories[(clean_owner, tcg_id, card_id)]
                inv.locked_qty += needed_counts[card_id]
                locked_entries.append(inv)

            now = _utc_now()
            loan = DeckLoanRecord(
                loan_id=f"loan-{tcg_id}-{uuid.uuid4().hex[:8]}",
                tcg_id=tcg_id,
                owner_user_id=clean_owner,
                borrower_user_id=clean_borrower,
                deck_name=clean_deck_name,
                deck_cards=clean_cards,
                allowed_contexts=contexts,
                duration_hours=duration_hours,
                status="active",
                loaned_at=now.isoformat(),
                expires_at=(now + timedelta(hours=duration_hours)).isoformat(),
            )
            self._loans[loan.loan_id] = loan
            self._persist_loan_and_entries_atomic_db(loan, locked_entries)
            return loan

    def verify_loan_playable(
        self,
        loan_id: str,
        *,
        borrower_user_id: str,
        match_context: str = "friendly",
        as_of_iso: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            self.sweep_expired(as_of_iso=as_of_iso)
            loan = self._loans.get(loan_id)
            if loan is None:
                raise KeyError(f"Préstamo '{loan_id}' no encontrado.")

            ctx = match_context.strip().lower()
            if loan.borrower_user_id != borrower_user_id:
                return {
                    "playable": False,
                    "loan_id": loan_id,
                    "loan_status": loan.status,
                    "reason": "El usuario no coincide con el prestatario autorizado del mazo.",
                }
            if loan.status != "active":
                return {
                    "playable": False,
                    "loan_id": loan_id,
                    "loan_status": loan.status,
                    "reason": f"El préstamo ya no está activo (estado: '{loan.status}').",
                }
            if ctx not in loan.allowed_contexts:
                return {
                    "playable": False,
                    "loan_id": loan_id,
                    "loan_status": loan.status,
                    "reason": f"El contexto '{ctx}' no está permitido para este préstamo ({loan.allowed_contexts}).",
                }
            return {
                "playable": True,
                "loan_id": loan_id,
                "loan_status": loan.status,
                "tcg_id": loan.tcg_id,
                "deck_name": loan.deck_name,
                "deck_cards": list(loan.deck_cards),
                "expires_at": loan.expires_at,
            }

    def end_deck_loan(
        self,
        loan_id: str,
        *,
        acting_user_id: str,
        action: Literal["return", "revoke"],
    ) -> DeckLoanRecord:
        clean_actor = ensure_safe_string(acting_user_id, field_name="acting_user_id", max_len=64)

        with self._lock:
            self.sweep_expired()
            loan = self._loans.get(loan_id)
            if loan is None:
                raise KeyError(f"Préstamo '{loan_id}' no encontrado.")
            if loan.status != "active":
                raise ValueError(f"El préstamo ya finalizó con estado '{loan.status}'.")

            if action == "return" and clean_actor != loan.borrower_user_id:
                raise ValueError("Solo el prestatario puede devolver el mazo.")
            if action == "revoke" and clean_actor != loan.owner_user_id:
                raise ValueError("Solo el propietario puede revocar el préstamo.")

            released_entries = self._release_loan_locks_in_mem(loan)
            loan.status = "returned" if action == "return" else "revoked"
            loan.ended_at = _utc_now().isoformat()
            self._persist_loan_and_entries_atomic_db(loan, released_entries)
            return loan

    def list_deck_loans(
        self,
        *,
        user_id: str | None = None,
        tcg_id: str | None = None,
        status: str | None = None,
    ) -> list[DeckLoanRecord]:
        with self._lock:
            self.sweep_expired()
            items = list(self._loans.values())
        if user_id:
            items = [
                l for l in items if user_id in {l.owner_user_id, l.borrower_user_id}
            ]
        if tcg_id:
            key = tcg_id.strip().lower()
            items = [l for l in items if l.tcg_id == key]
        if status:
            st = status.strip().lower()
            items = [l for l in items if l.status == st]
        return sorted(items, key=lambda l: l.loaned_at)

    def sweep_expired(self, *, as_of_iso: str | None = None) -> dict[str, int]:
        with self._lock:
            now = _utc_now(as_of_iso)
            expired_offers = 0
            expired_loans = 0

            for offer in self._offers.values():
                if offer.status == "pending" and now >= _utc_now(offer.expires_at):
                    released = self._release_offer_escrow_in_mem(offer)
                    offer.status = "expired"
                    offer.resolved_at = now.isoformat()
                    self._persist_offer_and_entries_atomic_db(offer, released)
                    expired_offers += 1

            for loan in self._loans.values():
                if loan.status == "active" and now >= _utc_now(loan.expires_at):
                    released = self._release_loan_locks_in_mem(loan)
                    loan.status = "expired"
                    loan.ended_at = now.isoformat()
                    self._persist_loan_and_entries_atomic_db(loan, released)
                    expired_loans += 1

            return {"expired_offers": expired_offers, "expired_loans": expired_loans}

    # --- Helpers internos ---

    def _serialize_inventory(self, entry: InventoryEntry) -> dict[str, Any]:
        return {
            "user_id": entry.user_id,
            "tcg_id": entry.tcg_id,
            "card_id": entry.card_id,
            "rarity": entry.rarity,
            "owned_qty": entry.owned_qty,
            "locked_qty": entry.locked_qty,
            "available_qty": entry.available_qty,
        }

    def _consolidate_bundle(self, items: list[CardBundleItem]) -> list[CardBundleItem]:
        qty_map: dict[str, int] = {}
        rarity_map: dict[str, str] = {}
        for item in items:
            cid = ensure_safe_string(item.card_id, field_name="card_id", max_len=120)
            rar = ensure_safe_string(item.rarity, field_name="rarity", max_len=32).lower()
            qty_map[cid] = qty_map.get(cid, 0) + item.quantity
            rarity_map[cid] = rar
        return [
            CardBundleItem(card_id=cid, quantity=qty_map[cid], rarity=rarity_map[cid])
            for cid in sorted(qty_map.keys())
        ]

    def _validate_rarity_parity(
        self,
        offered: list[CardBundleItem],
        requested: list[CardBundleItem],
    ) -> None:
        offered_score = sum(i.quantity * _rarity_score(i.rarity) for i in offered)
        requested_score = sum(i.quantity * _rarity_score(i.rarity) for i in requested)
        high = max(offered_score, requested_score)
        low = max(1, min(offered_score, requested_score))
        if high > low * 2:
            raise ValueError(
                f"Desbalance de paridad de rareza en intercambio P2P "
                f"(puntaje ofrecido: {offered_score} vs solicitado: {requested_score}; "
                f"máxima proporción permitida 2:1)."
            )

    def _release_offer_escrow_in_mem(self, offer: TradeOffer) -> list[InventoryEntry]:
        released: list[InventoryEntry] = []
        for item in sorted(offer.offered_cards, key=lambda c: c.card_id):
            inv = self._inventories.get((offer.proposer_user_id, offer.tcg_id, item.card_id))
            if inv is not None:
                inv.locked_qty = max(0, inv.locked_qty - item.quantity)
                released.append(inv)
        return released

    def _release_loan_locks_in_mem(self, loan: DeckLoanRecord) -> list[InventoryEntry]:
        released: list[InventoryEntry] = []
        counts = Counter(loan.deck_cards)
        for card_id in sorted(counts.keys()):
            inv = self._inventories.get((loan.owner_user_id, loan.tcg_id, card_id))
            if inv is not None:
                inv.locked_qty = max(0, inv.locked_qty - counts[card_id])
                released.append(inv)
        return released

    # --- Transacciones atómicas PostgreSQL 17 con SELECT ... FOR UPDATE ---

    def _lock_and_upsert_entries_cursor(
        self, cur: Any, entries: list[InventoryEntry]
    ) -> None:
        ordered = sorted(entries, key=lambda e: (e.user_id, e.tcg_id, e.card_id))
        for entry in ordered:
            cur.execute(
                """
                SELECT owned_qty, locked_qty
                FROM p2p_trade_inventories
                WHERE user_id = %s AND tcg_id = %s AND card_id = %s
                FOR UPDATE
                """,
                (entry.user_id, entry.tcg_id, entry.card_id),
            )
            cur.execute(
                """
                INSERT INTO p2p_trade_inventories (
                    user_id, tcg_id, card_id, rarity, owned_qty, locked_qty, updated_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, NOW())
                ON CONFLICT (user_id, tcg_id, card_id) DO UPDATE SET
                    rarity = EXCLUDED.rarity,
                    owned_qty = EXCLUDED.owned_qty,
                    locked_qty = EXCLUDED.locked_qty,
                    updated_at = NOW()
                """,
                (
                    entry.user_id,
                    entry.tcg_id,
                    entry.card_id,
                    entry.rarity,
                    entry.owned_qty,
                    entry.locked_qty,
                ),
            )

    def _persist_entries_atomic_db(self, entries: list[InventoryEntry]) -> None:
        if not self._dsn or not entries:
            return
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    self._lock_and_upsert_entries_cursor(cur, entries)
                conn.commit()
        except Exception:
            return

    def _persist_offer_and_entries_atomic_db(
        self, offer: TradeOffer, entries: list[InventoryEntry]
    ) -> None:
        if not self._dsn:
            return
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT status FROM p2p_trade_offers WHERE offer_id = %s FOR UPDATE",
                        (offer.offer_id,),
                    )
                    self._lock_and_upsert_entries_cursor(cur, entries)
                    cur.execute(
                        """
                        INSERT INTO p2p_trade_offers (
                            offer_id, tcg_id, proposer_user_id, recipient_user_id,
                            offered_cards, requested_cards, enforce_rarity_parity,
                            status, note, expires_at, resolved_at
                        )
                        VALUES (%s, %s, %s, %s, %s::jsonb, %s::jsonb, %s, %s, %s, %s, %s)
                        ON CONFLICT (offer_id) DO UPDATE SET
                            status = EXCLUDED.status,
                            resolved_at = EXCLUDED.resolved_at
                        """,
                        (
                            offer.offer_id,
                            offer.tcg_id,
                            offer.proposer_user_id,
                            offer.recipient_user_id,
                            json.dumps([c.model_dump() for c in offer.offered_cards]),
                            json.dumps([c.model_dump() for c in offer.requested_cards]),
                            offer.enforce_rarity_parity,
                            offer.status,
                            offer.note,
                            offer.expires_at,
                            offer.resolved_at,
                        ),
                    )
                conn.commit()
        except Exception:
            return

    def _persist_loan_and_entries_atomic_db(
        self, loan: DeckLoanRecord, entries: list[InventoryEntry]
    ) -> None:
        if not self._dsn:
            return
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT status FROM p2p_deck_loans WHERE loan_id = %s FOR UPDATE",
                        (loan.loan_id,),
                    )
                    self._lock_and_upsert_entries_cursor(cur, entries)
                    cur.execute(
                        """
                        INSERT INTO p2p_deck_loans (
                            loan_id, tcg_id, owner_user_id, borrower_user_id,
                            deck_name, deck_cards, allowed_contexts, duration_hours,
                            status, loaned_at, expires_at, ended_at
                        )
                        VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s, %s, %s, %s, %s)
                        ON CONFLICT (loan_id) DO UPDATE SET
                            status = EXCLUDED.status,
                            ended_at = EXCLUDED.ended_at
                        """,
                        (
                            loan.loan_id,
                            loan.tcg_id,
                            loan.owner_user_id,
                            loan.borrower_user_id,
                            loan.deck_name,
                            json.dumps(loan.deck_cards),
                            json.dumps(loan.allowed_contexts),
                            loan.duration_hours,
                            loan.status,
                            loan.loaned_at,
                            loan.expires_at,
                            loan.ended_at,
                        ),
                    )
                conn.commit()
        except Exception:
            return