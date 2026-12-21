# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import hashlib
import json
import random
import threading
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

from card_tcg_ia.api.infra.idempotency import ensure_safe_string
from card_tcg_ia.economy.currency_service import (
    CurrencyCode,
    MultiTCGCurrencyAndPaymentService,
    TCG_TO_SOFT_CURRENCY,
)
from card_tcg_ia.social.p2p_exchange import CardBundleItem, P2PExchangeService

StoreTCGScope = Literal["duel_monsters", "pokemon", "magic", "global"]

EQUIPPABLE_CATEGORIES_BY_TCG: dict[str, set[str]] = {
    "duel_monsters": {
        "character",
        "duel_disk",
        "playmat",
        "card_sleeve",
        "profile_frame",
    },
    "pokemon": {
        "character",
        "flip_coin",
        "damage_counters_set",
        "playmat",
        "card_sleeve",
        "deck_box",
        "profile_frame",
    },
    "magic": {
        "character",
        "battlefield_arena",
        "table_companion",
        "basic_land_art",
        "card_sleeve",
        "profile_frame",
    },
}


class VirtualStoreItem(BaseModel):
    item_sku: str
    tcg_id: StoreTCGScope
    category: str
    name: str
    description: str = ""
    soft_currency_code: CurrencyCode | None = None
    soft_price: int | None = Field(default=None, ge=1)
    gem_price: int | None = Field(default=None, ge=1)
    max_per_user: int = Field(default=1, ge=1, le=9999)
    is_equippable: bool = False
    grant_payload: dict[str, Any] = Field(default_factory=dict)
    active: bool = True


class OwnedStoreItemRecord(BaseModel):
    user_id: str
    item_sku: str
    tcg_id: StoreTCGScope
    category: str
    quantity: int = Field(default=1, ge=1)
    is_equipped: bool = False
    last_ledger_entry_id: str
    acquired_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


def _build_seed_store_catalog() -> list[VirtualStoreItem]:
    return [
        # ==================== YU-GI-OH! (duel_monsters) ====================
        VirtualStoreItem(
            item_sku="ygo_pack_legend_blue_eyes",
            tcg_id="duel_monsters",
            category="booster_pack",
            name="Sobre: Leyenda del Dragón Blanco (5 Cartas)",
            description="Incluye 4 cartas comunes/raras y 1 carta Super/Ultra Rare garantizada.",
            soft_currency_code="KAIBA_CREDITS",
            soft_price=500,
            gem_price=50,
            max_per_user=999,
            is_equippable=False,
            grant_payload={
                "kind": "booster",
                "cards_count": 5,
                "common_pool": ["celtic-guardian", "mystical-elf", "fissure", "trap-hole"],
                "featured_pool": [
                    {"card_id": "blue-eyes-white-dragon", "rarity": "ultra_rare"},
                    {"card_id": "dark-magician", "rarity": "ultra_rare"},
                    {"card_id": "red-eyes-black-dragon", "rarity": "super_rare"},
                ],
            },
        ),
        VirtualStoreItem(
            item_sku="ygo_struct_kaiba_evolution",
            tcg_id="duel_monsters",
            category="structure_deck",
            name="Structure Deck: Kaiba Corp Evolution",
            description="Mazo táctico listo para jugar con soporte de Dragones de Luz.",
            soft_currency_code="KAIBA_CREDITS",
            soft_price=2500,
            gem_price=250,
            max_per_user=3,
            is_equippable=False,
            grant_payload={
                "kind": "fixed_bundle",
                "cards": [
                    {"card_id": "blue-eyes-white-dragon", "quantity": 1, "rarity": "ultra_rare"},
                    {"card_id": "lord-of-d", "quantity": 2, "rarity": "super_rare"},
                    {"card_id": "flute-of-summoning-dragon", "quantity": 2, "rarity": "rare"},
                ],
            },
        ),
        VirtualStoreItem(
            item_sku="ygo_char_seto_kaiba_dsod",
            tcg_id="duel_monsters",
            category="character",
            name="Duelista: Seto Kaiba ( Traje Orbital KC )",
            description="Avatar jugable con líneas exclusivas del narrador estilo Shonen.",
            soft_currency_code="KAIBA_CREDITS",
            soft_price=4500,
            gem_price=400,
            max_per_user=1,
            is_equippable=True,
        ),
        VirtualStoreItem(
            item_sku="ygo_disk_kc_holographic",
            tcg_id="duel_monsters",
            category="duel_disk",
            name="Disco de Duelo: Holograma KaibaCorp V4",
            description="Accesorio de brazo con proyección azul neón en la mesa de duelo.",
            soft_currency_code="KAIBA_CREDITS",
            soft_price=3200,
            gem_price=300,
            max_per_user=1,
            is_equippable=True,
        ),
        VirtualStoreItem(
            item_sku="ygo_mat_shadow_realm_shrine",
            tcg_id="duel_monsters",
            category="playmat",
            name="Tablero de Mesa: Santuario Milenario",
            description="Tablero con zonas talladas en piedra egipcia y efectos reactivos.",
            soft_currency_code="KAIBA_CREDITS",
            soft_price=2800,
            gem_price=260,
            max_per_user=1,
            is_equippable=True,
        ),
        VirtualStoreItem(
            item_sku="ygo_sleeve_millennium_gold",
            tcg_id="duel_monsters",
            category="card_sleeve",
            name="Fundas: Reliquia del Ojo Milenario",
            description="Fundas doradas metálicas para Main Deck y Extra Deck.",
            soft_currency_code="KAIBA_CREDITS",
            soft_price=1500,
            gem_price=140,
            max_per_user=1,
            is_equippable=True,
        ),
        VirtualStoreItem(
            item_sku="ygo_foil_prismatic_ticket",
            tcg_id="duel_monsters",
            category="card_foil_upgrade",
            name=" Catalizador Prismático / Royal Finish",
            description="Ítem exclusivo de Gemas para mejorar el acabado visual de una carta favorita.",
            soft_currency_code=None,
            soft_price=None,
            gem_price=350,
            max_per_user=50,
            is_equippable=False,
        ),
        # ==================== POKÉMON TCG (pokemon) ====================
        VirtualStoreItem(
            item_sku="pkm_pack_scarlet_sparks",
            tcg_id="pokemon",
            category="booster_pack",
            name="Sobre: Chispas Carmesí (5 Cartas)",
            description="Contiene 4 cartas de expansión y 1 carta Holo o Pokémon ex.",
            soft_currency_code="POKE_TOKENS",
            soft_price=450,
            gem_price=50,
            max_per_user=999,
            is_equippable=False,
            grant_payload={
                "kind": "booster",
                "cards_count": 5,
                "common_pool": ["pikachu", "charmander", "ultra-ball", "professors-research"],
                "featured_pool": [
                    {"card_id": "charizard-ex", "rarity": "ultra_rare"},
                    {"card_id": "miraidon-ex", "rarity": "ultra_rare"},
                    {"card_id": "gardevoir-ex", "rarity": "holo_rare"},
                ],
            },
        ),
        VirtualStoreItem(
            item_sku="pkm_deck_charizard_league",
            tcg_id="pokemon",
            category="structure_deck",
            name="League Battle Deck: Llama Imperial ex",
            description="Paquete competitivo de fuego con entrenadores clave.",
            soft_currency_code="POKE_TOKENS",
            soft_price=2400,
            gem_price=280,
            max_per_user=2,
            is_equippable=False,
            grant_payload={
                "kind": "fixed_bundle",
                "cards": [
                    {"card_id": "charizard-ex", "quantity": 1, "rarity": "ultra_rare"},
                    {"card_id": "rare-candy", "quantity": 2, "rarity": "uncommon"},
                    {"card_id": "basic_fire_energy", "quantity": 4, "rarity": "common"},
                ],
            },
        ),
        VirtualStoreItem(
            item_sku="pkm_char_champion_cynthia",
            tcg_id="pokemon",
            category="character",
            name="Entrenadora: Campeona de Sinnoh",
            description="Avatar de liga con animación de entrada de Garchomp.",
            soft_currency_code="POKE_TOKENS",
            soft_price=4000,
            gem_price=420,
            max_per_user=1,
            is_equippable=True,
        ),
        VirtualStoreItem(
            item_sku="pkm_coin_lugia_silver",
            tcg_id="pokemon",
            category="flip_coin",
            name="Moneda de Lanzamiento: Guardián de Plata",
            description="Moneda física 3D con estela marina para tiradas de cara o cruz.",
            soft_currency_code="POKE_TOKENS",
            soft_price=1600,
            gem_price=160,
            max_per_user=1,
            is_equippable=True,
        ),
        VirtualStoreItem(
            item_sku="pkm_counters_acrylic_pro",
            tcg_id="pokemon",
            category="damage_counters_set",
            name="Contadores Acrílicos & Marcador VSTAR Cristal",
            description="Dados translúcidos y marcadores animados de Quemado/Envenenado.",
            soft_currency_code="POKE_TOKENS",
            soft_price=1800,
            gem_price=180,
            max_per_user=1,
            is_equippable=True,
        ),
        VirtualStoreItem(
            item_sku="pkm_mat_cerulean_stadium",
            tcg_id="pokemon",
            category="playmat",
            name="Tapete Oficial: Estadio Celeste",
            description="Tapete con zonas marcadas para Activo, 5 en Banca y 6 Premios.",
            soft_currency_code="POKE_TOKENS",
            soft_price=2500,
            gem_price=250,
            max_per_user=1,
            is_equippable=True,
        ),
        VirtualStoreItem(
            item_sku="pkm_sleeve_master_ball_holo",
            tcg_id="pokemon",
            category="card_sleeve",
            name="Fundas: Master Ball Holográfica",
            description="Fundas púrpura iridiscentes para mazo de 60 cartas.",
            soft_currency_code="POKE_TOKENS",
            soft_price=1400,
            gem_price=140,
            max_per_user=1,
            is_equippable=True,
        ),
        VirtualStoreItem(
            item_sku="pkm_box_leather_elite",
            tcg_id="pokemon",
            category="deck_box",
            name="Caja de Mazo: Élite Magnética",
            description="Estuche visual en el constructor de mazos y antesala de torneo.",
            soft_currency_code="POKE_TOKENS",
            soft_price=1200,
            gem_price=120,
            max_per_user=1,
            is_equippable=True,
        ),
        # ==================== MAGIC: THE GATHERING (magic) ====================
        VirtualStoreItem(
            item_sku="mtg_pack_multiverse_horizons",
            tcg_id="magic",
            category="booster_pack",
            name="Play Booster: Horizontes del Éter (5 Cartas)",
            description="Contiene hechizos icónicos y 1 Rara o Mítica garantizada.",
            soft_currency_code="AETHER_GOLD",
            soft_price=1000,
            gem_price=100,
            max_per_user=999,
            is_equippable=False,
            grant_payload={
                "kind": "booster",
                "cards_count": 5,
                "common_pool": ["lightning-bolt", "counterspell", "llanowar-elves", "opt"],
                "featured_pool": [
                    {"card_id": "sheoldred-the-apocalypse", "rarity": "mythic"},
                    {"card_id": "the-one-ring-proxy", "rarity": "mythic"},
                    {"card_id": "teferi-hero-of-dominaria", "rarity": "rare"},
                ],
            },
        ),
        VirtualStoreItem(
            item_sku="mtg_cmd_arcane_dominion",
            tcg_id="magic",
            category="commander_deck",
            name="Mazo Commander: Dominio Arcano",
            description="Núcleo singleton con cartas clave para mesas Commander/Brawl.",
            soft_currency_code="AETHER_GOLD",
            soft_price=3500,
            gem_price=350,
            max_per_user=2,
            is_equippable=False,
            grant_payload={
                "kind": "fixed_bundle",
                "cards": [
                    {"card_id": "sol-ring", "quantity": 1, "rarity": "rare"},
                    {"card_id": "arcane-signet", "quantity": 1, "rarity": "uncommon"},
                    {"card_id": "command-tower", "quantity": 1, "rarity": "common"},
                ],
            },
        ),
        VirtualStoreItem(
            item_sku="mtg_char_jace_mind_sculptor",
            tcg_id="magic",
            category="character",
            name="Planeswalker: Escultor Mental",
            description="Avatar animado con efectos de runas azules al resolver hechizos.",
            soft_currency_code="AETHER_GOLD",
            soft_price=4200,
            gem_price=400,
            max_per_user=1,
            is_equippable=True,
        ),
        VirtualStoreItem(
            item_sku="mtg_arena_kamigawa_neon",
            tcg_id="magic",
            category="battlefield_arena",
            name="Campo de Batalla: Azoteas de Kamigawa Neón",
            description="Tablero cyberpunk interactivo con lluvia y hologramas reactivos.",
            soft_currency_code="AETHER_GOLD",
            soft_price=3400,
            gem_price=320,
            max_per_user=1,
            is_equippable=True,
        ),
        VirtualStoreItem(
            item_sku="mtg_pet_clockwork_owl",
            tcg_id="magic",
            category="table_companion",
            name="Mascota de Mesa: Búho Mecánico de Urza",
            description="Compañero interactivo exclusivo de Gemas que reacciona a críticos.",
            soft_currency_code=None,
            soft_price=None,
            gem_price=450,
            max_per_user=1,
            is_equippable=True,
        ),
        VirtualStoreItem(
            item_sku="mtg_lands_stained_glass_bundle",
            tcg_id="magic",
            category="basic_land_art",
            name="Set Tierras Básicas: Vitrales de Dominaria",
            description="Estilo Full-Art vitral para Llanura, Isla, Pantano, Montaña y Bosque.",
            soft_currency_code="AETHER_GOLD",
            soft_price=3000,
            gem_price=280,
            max_per_user=1,
            is_equippable=True,
        ),
        VirtualStoreItem(
            item_sku="mtg_sleeve_black_lotus_velvet",
            tcg_id="magic",
            category="card_sleeve",
            name="Fundas: Terciopelo Loto Ancestral",
            description="Fundas oscuras con borde floral iridiscente.",
            soft_currency_code="AETHER_GOLD",
            soft_price=1800,
            gem_price=170,
            max_per_user=1,
            is_equippable=True,
        ),
        VirtualStoreItem(
            item_sku="mtg_token_draft_entry",
            tcg_id="magic",
            category="draft_entry_token",
            name="Ficha de Entrada: Sala Booster / Cube Draft",
            description="Pase canjeable por un asiento competitivo de evento Draft.",
            soft_currency_code="AETHER_GOLD",
            soft_price=2500,
            gem_price=250,
            max_per_user=20,
            is_equippable=False,
        ),
        # ==================== GLOBAL (NEXUS_GEMS) ====================
        VirtualStoreItem(
            item_sku="global_frame_nexus_founder_2026",
            tcg_id="global",
            category="profile_frame",
            name="Marco Global: Fundador Nexus Multi-TCG",
            description="Marco animado visible en los 3 mundos TCG y clasificaciones de torneo.",
            soft_currency_code=None,
            soft_price=None,
            gem_price=500,
            max_per_user=1,
            is_equippable=True,
        ),
    ]


class VirtualStoreService:
    """
    Motor de Tienda Virtual Multi-TCG con soporte de compra dual (Moneda del TCG o Gemas Nexus),
    entrega automática de sobres/cartas e inventario de equipamiento activo (Loadout).
    """

    def __init__(
        self,
        *,
        currency_service: MultiTCGCurrencyAndPaymentService,
        p2p_exchange_service: P2PExchangeService | None = None,
        dsn: str | None = None,
    ) -> None:
        self._currency = currency_service
        self._p2p = p2p_exchange_service
        self._dsn = dsn
        self._lock = threading.RLock()
        self._catalog: dict[str, VirtualStoreItem] = {
            item.item_sku: item for item in _build_seed_store_catalog()
        }
        self._owned: dict[tuple[str, str], OwnedStoreItemRecord] = {}
        self._seed_catalog_db_best_effort()

    def list_catalog(
        self,
        tcg_id: str,
        *,
        category: str | None = None,
        include_global: bool = True,
    ) -> dict[str, Any]:
        key_tcg = tcg_id.strip().lower()
        if key_tcg not in {"duel_monsters", "pokemon", "magic", "global"}:
            raise ValueError(f"Tienda para '{tcg_id}' no soportada.")

        with self._lock:
            allowed_scopes = {key_tcg, "global"} if include_global else {key_tcg}
            items = [
                i for i in self._catalog.values() if i.active and i.tcg_id in allowed_scopes
            ]
            if category:
                cat = category.strip().lower()
                items = [i for i in items if i.category == cat]

            categories_present = sorted({i.category for i in items})
            native_currency = TCG_TO_SOFT_CURRENCY.get(key_tcg, "NEXUS_GEMS")

            return {
                "tcg_id": key_tcg,
                "native_soft_currency": native_currency,
                "premium_currency": "NEXUS_GEMS",
                "categories": categories_present,
                "count": len(items),
                "items": [i.model_dump() for i in items],
            }

    def purchase_store_item(
        self,
        *,
        user_id: str,
        tcg_id: str,
        item_sku: str,
        pay_with_currency: CurrencyCode,
        quantity: int = 1,
    ) -> dict[str, Any]:
        clean_uid = ensure_safe_string(user_id, field_name="user_id", max_len=64)
        clean_sku = ensure_safe_string(item_sku, field_name="item_sku", max_len=80)
        key_tcg = tcg_id.strip().lower()

        if key_tcg not in {"duel_monsters", "pokemon", "magic", "global"}:
            raise ValueError(f"Mundo de tienda '{tcg_id}' inválido.")
        if quantity < 1 or quantity > 20:
            raise ValueError("La cantidad por compra debe estar entre 1 y 20 unidades.")

        with self._lock:
            item = self._catalog.get(clean_sku)
            if item is None or not item.active:
                raise KeyError(f"El artículo '{clean_sku}' no existe o no está disponible.")

            if item.tcg_id != "global" and key_tcg != "global" and item.tcg_id != key_tcg:
                raise ValueError(
                    f"El artículo '{clean_sku}' pertenece a la tienda '{item.tcg_id}', no a '{key_tcg}'."
                )

            # Validar divisa de pago autorizada para este SKU
            unit_price: int
            if pay_with_currency == "NEXUS_GEMS":
                if item.gem_price is None:
                    raise ValueError(
                        f"El artículo '{item.name}' no admite compra con Gemas Nexus."
                    )
                unit_price = item.gem_price
            else:
                if item.soft_currency_code is None or item.soft_price is None:
                    raise ValueError(
                        f"El artículo '{item.name}' es exclusivo de Gemas Nexus."
                    )
                if pay_with_currency != item.soft_currency_code:
                    raise ValueError(
                        f"Divisa inválida: '{item.name}' solo acepta '{item.soft_currency_code}' o 'NEXUS_GEMS', "
                        f"no '{pay_with_currency}'."
                    )
                unit_price = item.soft_price

            own_key = (clean_uid, clean_sku)
            existing = self._owned.get(own_key)
            current_qty = existing.quantity if existing else 0
            if current_qty + quantity > item.max_per_user:
                raise ValueError(
                    f"Límite por cuenta alcanzado para '{item.name}' "
                    f"(posees: {current_qty}, máximo permitido: {item.max_per_user})."
                )

            total_cost = unit_price * quantity
            purchase_ref = (
                f"store_buy:{clean_uid}:{clean_sku}:q{current_qty + quantity}:"
                f"{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')}"
            )

            # Débito atómico con firma HMAC-SHA256 en el libro contable
            ledger_entry = self._currency.debit_currency_atomic(
                user_id=clean_uid,
                currency_code=pay_with_currency,
                amount=total_cost,
                tx_type="store_purchase",
                reference_id=purchase_ref,
                description=f"Compra tienda ({item.tcg_id}): {quantity}x {item.name}",
                counterparty_account=f"SYSTEM_STORE_{item.tcg_id.upper()}",
            )

            if existing is None:
                record = OwnedStoreItemRecord(
                    user_id=clean_uid,
                    item_sku=clean_sku,
                    tcg_id=item.tcg_id,
                    category=item.category,
                    quantity=quantity,
                    is_equipped=False,
                    last_ledger_entry_id=ledger_entry.entry_id,
                )
            else:
                existing.quantity += quantity
                existing.last_ledger_entry_id = ledger_entry.entry_id
                record = existing

            self._owned[own_key] = record
            self._persist_owned_item_db(record)

            # Si el producto otorga cartas (sobre o structure deck), resolver y entregar al jugador
            granted_cards = self._deliver_card_grants_if_applicable(
                user_id=clean_uid,
                item=item,
                quantity=quantity,
                seed_material=ledger_entry.entry_hmac,
            )

            return {
                "purchased": True,
                "user_id": clean_uid,
                "item_sku": item.item_sku,
                "item_name": item.name,
                "tcg_id": item.tcg_id,
                "category": item.category,
                "quantity_bought": quantity,
                "owned_quantity": record.quantity,
                "currency_used": pay_with_currency,
                "total_paid": total_cost,
                "remaining_balance": ledger_entry.balance_after,
                "ledger_entry_id": ledger_entry.entry_id,
                "ledger_entry_hmac": ledger_entry.entry_hmac,
                "granted_cards": granted_cards,
            }

    def equip_cosmetic_item(
        self,
        *,
        user_id: str,
        tcg_id: Literal["duel_monsters", "pokemon", "magic"],
        item_sku: str,
    ) -> dict[str, Any]:
        clean_uid = ensure_safe_string(user_id, field_name="user_id", max_len=64)
        clean_sku = ensure_safe_string(item_sku, field_name="item_sku", max_len=80)

        with self._lock:
            item = self._catalog.get(clean_sku)
            if item is None:
                raise KeyError(f"El artículo '{clean_sku}' no existe.")
            if not item.is_equippable:
                raise ValueError(
                    f"El artículo '{item.name}' (categoría '{item.category}') es consumible y no se equipa."
                )
            if item.tcg_id not in {tcg_id, "global"}:
                raise ValueError(
                    f"No puedes equipar un accesorio de '{item.tcg_id}' en tu perfil de '{tcg_id}'."
                )
            allowed_slots = EQUIPPABLE_CATEGORIES_BY_TCG[tcg_id]
            if item.category not in allowed_slots:
                raise ValueError(
                    f"La ranura '{item.category}' no aplica para la mesa de '{tcg_id}'."
                )

            owned = self._owned.get((clean_uid, clean_sku))
            if owned is None or owned.quantity < 1:
                raise PermissionError(
                    f"No posees el accesorio '{item.name}' en tu inventario."
                )

            # Desequipar otros accesorios de la misma categoría para ese mundo TCG
            for (uid, _sku), rec in self._owned.items():
                if (
                    uid == clean_uid
                    and rec.category == item.category
                    and rec.tcg_id in {tcg_id, "global"}
                    and rec.is_equipped
                ):
                    rec.is_equipped = False
                    self._persist_owned_item_db(rec)

            owned.is_equipped = True
            self._persist_owned_item_db(owned)
            return self.get_user_loadout_and_inventory(clean_uid, tcg_id=tcg_id)

    def get_user_loadout_and_inventory(
        self,
        user_id: str,
        *,
        tcg_id: str | None = None,
    ) -> dict[str, Any]:
        clean_uid = ensure_safe_string(user_id, field_name="user_id", max_len=64)
        with self._lock:
            user_items = [
                rec for (uid, _), rec in self._owned.items() if uid == clean_uid
            ]
            if tcg_id:
                key_tcg = tcg_id.strip().lower()
                user_items = [
                    rec for rec in user_items if rec.tcg_id in {key_tcg, "global"}
                ]

            equipped_slots: dict[str, dict[str, Any]] = {}
            inventory_out: list[dict[str, Any]] = []

            for rec in sorted(user_items, key=lambda r: (r.tcg_id, r.category, r.item_sku)):
                cat_item = self._catalog.get(rec.item_sku)
                serialized = {
                    **rec.model_dump(),
                    "name": cat_item.name if cat_item else rec.item_sku,
                    "is_equippable": cat_item.is_equippable if cat_item else False,
                }
                inventory_out.append(serialized)
                if rec.is_equipped:
                    slot_key = (
                        f"{tcg_id}:{rec.category}"
                        if tcg_id
                        else f"{rec.tcg_id}:{rec.category}"
                    )
                    equipped_slots[slot_key] = {
                        "item_sku": rec.item_sku,
                        "name": serialized["name"],
                        "category": rec.category,
                        "tcg_id": rec.tcg_id,
                    }

            return {
                "user_id": clean_uid,
                "tcg_filter": tcg_id,
                "owned_count": len(inventory_out),
                "equipped_loadout": equipped_slots,
                "items": inventory_out,
            }

    # --- Entrega de Cartas / Sobres al Inventario del Jugador ---

    def _deliver_card_grants_if_applicable(
        self,
        *,
        user_id: str,
        item: VirtualStoreItem,
        quantity: int,
        seed_material: str,
    ) -> list[dict[str, Any]]:
        payload = item.grant_payload
        if not payload or item.tcg_id == "global":
            return []

        seed_int = int(hashlib.sha256(seed_material.encode("utf-8")).hexdigest()[:16], 16)
        rng = random.Random(seed_int)
        pulled_totals: dict[tuple[str, str], int] = {}

        kind = payload.get("kind")
        if kind == "booster":
            commons = list(payload.get("common_pool") or [])
            featured = list(payload.get("featured_pool") or [])
            cards_per_pack = int(payload.get("cards_count", 5))
            for _ in range(quantity):
                for _ in range(max(0, cards_per_pack - 1)):
                    if commons:
                        cid = str(rng.choice(commons))
                        pulled_totals[(cid, "common")] = (
                            pulled_totals.get((cid, "common"), 0) + 1
                        )
                if featured:
                    hit = rng.choice(featured)
                    cid = str(hit["card_id"])
                    rar = str(hit.get("rarity", "ultra_rare"))
                    pulled_totals[(cid, rar)] = pulled_totals.get((cid, rar), 0) + 1

        elif kind == "fixed_bundle":
            for entry in payload.get("cards", []):
                cid = str(entry["card_id"])
                rar = str(entry.get("rarity", "common"))
                qty = int(entry.get("quantity", 1)) * quantity
                pulled_totals[(cid, rar)] = pulled_totals.get((cid, rar), 0) + qty

        if not pulled_totals:
            return []

        granted_list = [
            {"card_id": cid, "rarity": rar, "quantity": qty}
            for (cid, rar), qty in sorted(pulled_totals.items())
        ]

        # Sincronizar copias nuevas con el inventario del jugador en P2PExchangeService
        if self._p2p is not None and item.tcg_id in {"duel_monsters", "pokemon", "magic"}:
            existing_inv = {
                row["card_id"]: row
                for row in self._p2p.list_user_inventory(user_id, item.tcg_id)
            }
            upserts: list[CardBundleItem] = []
            for g in granted_list:
                prev_owned = int(existing_inv.get(g["card_id"], {}).get("owned_qty", 0))
                upserts.append(
                    CardBundleItem(
                        card_id=g["card_id"],
                        quantity=prev_owned + int(g["quantity"]),
                        rarity=g["rarity"],
                    )
                )
            self._p2p.upsert_inventory(
                user_id=user_id,
                tcg_id=item.tcg_id,  # type: ignore[arg-type]
                cards=upserts,
            )

        return granted_list

    # --- Persistencia PostgreSQL 17 (best-effort con FOR UPDATE) ---

    def _seed_catalog_db_best_effort(self) -> None:
        if not self._dsn:
            return
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    for item in self._catalog.values():
                        cur.execute(
                            """
                            INSERT INTO virtual_store_items (
                                item_sku, tcg_id, category, name, description,
                                soft_currency_code, soft_price, gem_price,
                                max_per_user, grant_payload, active
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)
                            ON CONFLICT (item_sku) DO UPDATE SET
                                soft_price = EXCLUDED.soft_price,
                                gem_price = EXCLUDED.gem_price,
                                active = EXCLUDED.active
                            """,
                            (
                                item.item_sku,
                                item.tcg_id,
                                item.category,
                                item.name,
                                item.description,
                                item.soft_currency_code,
                                item.soft_price,
                                item.gem_price,
                                item.max_per_user,
                                json.dumps(item.grant_payload),
                                item.active,
                            ),
                        )
                conn.commit()
        except Exception:
            return

    def _persist_owned_item_db(self, rec: OwnedStoreItemRecord) -> None:
        if not self._dsn:
            return
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT quantity FROM user_owned_store_items
                        WHERE user_id = %s AND item_sku = %s
                        FOR UPDATE
                        """,
                        (rec.user_id, rec.item_sku),
                    )
                    cur.execute(
                        """
                        INSERT INTO user_owned_store_items (
                            user_id, item_sku, tcg_id, category,
                            quantity, is_equipped, last_ledger_entry_id
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (user_id, item_sku) DO UPDATE SET
                            quantity = EXCLUDED.quantity,
                            is_equipped = EXCLUDED.is_equipped,
                            last_ledger_entry_id = EXCLUDED.last_ledger_entry_id
                        """,
                        (
                            rec.user_id,
                            rec.item_sku,
                            rec.tcg_id,
                            rec.category,
                            rec.quantity,
                            rec.is_equipped,
                            rec.last_ledger_entry_id,
                        ),
                    )
                conn.commit()
        except Exception:
            return