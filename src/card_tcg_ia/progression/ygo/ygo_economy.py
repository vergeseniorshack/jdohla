# free signals: https://194-242-56-10.sslip.io/m/gh
﻿from __future__ import annotations

import random
from collections import Counter

from card_tcg_ia.progression.ygo.models import (
    CardTraderOffer,
    OpenBoxPacksRequest,
    OpenBoxPacksResponse,
    RedeemTicketRequest,
    TicketRarity,
    YgoBoxSummary,
    YgoCollectionOverview,
    YgoDeckRecord,
    YgoDeckSaveRequest,
    YgoWallet,
)
from card_tcg_ia.progression.ygo.ygo_service import YgoProgressionService

_YGO_CARD_CATALOG: dict[str, dict] = {
    "dm-beud": {"card_id": "dm-beud", "name": "Blue-Eyes Ultimate Dragon", "rarity": "UR"},
    "dm-dark-magician": {"card_id": "dm-dark-magician", "name": "Dark Magician", "rarity": "UR"},
    "dm-sphere-kuriboh": {"card_id": "dm-sphere-kuriboh", "name": "Sphere Kuriboh", "rarity": "UR"},
    "dm-blue-eyes": {"card_id": "dm-blue-eyes", "name": "Blue-Eyes White Dragon", "rarity": "SR"},
    "dm-enemy-controller": {"card_id": "dm-enemy-controller", "name": "Enemy Controller", "rarity": "SR"},
    "dm-mirror-wall": {"card_id": "dm-mirror-wall", "name": "Mirror Wall", "rarity": "SR"},
    "dm-polymerization": {"card_id": "dm-polymerization", "name": "Polymerization", "rarity": "SR"},
    "dm-celtic-guardian": {"card_id": "dm-celtic-guardian", "name": "Celtic Guardian", "rarity": "R"},
    "dm-mystical-elf": {"card_id": "dm-mystical-elf", "name": "Mystical Elf", "rarity": "R"},
    "dm-fissure": {"card_id": "dm-fissure", "name": "Fissure", "rarity": "R"},
    "dm-trap-hole": {"card_id": "dm-trap-hole", "name": "Trap Hole", "rarity": "R"},
    "dm-kuriboh": {"card_id": "dm-kuriboh", "name": "Kuriboh", "rarity": "N"},
    "dm-silver-fang": {"card_id": "dm-silver-fang", "name": "Silver Fang", "rarity": "N"},
    "dm-feral-imp": {"card_id": "dm-feral-imp", "name": "Feral Imp", "rarity": "N"},
    "dm-winged-dragon": {"card_id": "dm-winged-dragon", "name": "Winged Dragon, Guardian of the Fortress #1", "rarity": "N"},
    "dm-dark-energy": {"card_id": "dm-dark-energy", "name": "Dark Energy", "rarity": "N"},
    "dm-reinforcements": {"card_id": "dm-reinforcements", "name": "Reinforcements", "rarity": "N"},
    "dm-castle-walls": {"card_id": "dm-castle-walls", "name": "Castle Walls", "rarity": "N"},
}

_BOX_DEFINITIONS: dict[str, dict] = {
    "the_ultimate_rising": {
        "name": "The Ultimate Rising (Mini Box)",
        "pack_cost_gems": 50,
        "cards_per_pack": 3,
        # 24 cartas = 8 sobres exactos
        "initial_pool": {
            "dm-beud": 1,
            "dm-enemy-controller": 1,
            "dm-mirror-wall": 1,
            "dm-celtic-guardian": 2,
            "dm-mystical-elf": 2,
            "dm-fissure": 2,
            "dm-kuriboh": 3,
            "dm-silver-fang": 3,
            "dm-feral-imp": 3,
            "dm-winged-dragon": 3,
            "dm-reinforcements": 3,
        },
    }
}

_CARD_TRADER_OFFERS: list[CardTraderOffer] = [
    CardTraderOffer(
        offer_id="ct-poly",
        card_id="dm-polymerization",
        card_name="Polymerization",
        rarity="SR",
        gold_cost=2000,
    ),
    CardTraderOffer(
        offer_id="ct-trap-hole",
        card_id="dm-trap-hole",
        card_name="Trap Hole",
        rarity="R",
        gold_cost=1200,
    ),
    CardTraderOffer(
        offer_id="ct-blue-eyes",
        card_id="dm-blue-eyes",
        card_name="Blue-Eyes White Dragon",
        rarity="SR",
        gold_cost=3500,
    ),
]

_STARTER_COLLECTION: dict[str, int] = {
    "dm-dark-magician": 1,
    "dm-blue-eyes": 1,
    "dm-celtic-guardian": 3,
    "dm-mystical-elf": 3,
    "dm-kuriboh": 3,
    "dm-silver-fang": 3,
    "dm-feral-imp": 3,
    "dm-winged-dragon": 3,
    "dm-dark-energy": 2,
    "dm-reinforcements": 2,
    "dm-castle-walls": 2,
}


class YgoEconomyAndDeckService:
    """Gestiona Cajas finitas (Boxes + Reset), canje de Tickets, Card Trader y Mazos validados."""

    def __init__(self, ygo_service: YgoProgressionService) -> None:
        self._ygo = ygo_service

    def _ensure_economy_fields(self, raw_profile: dict) -> None:
        changed = False
        if "collection" not in raw_profile:
            raw_profile["collection"] = dict(_STARTER_COLLECTION)
            changed = True
        if "boxes" not in raw_profile:
            raw_profile["boxes"] = {
                bid: dict(spec["initial_pool"]) for bid, spec in _BOX_DEFINITIONS.items()
            }
            changed = True
        if "decks" not in raw_profile:
            raw_profile["decks"] = {}
            changed = True
        if changed:
            self._ygo._save_state()

    def _build_box_summary(self, box_id: str, pool: dict[str, int]) -> YgoBoxSummary:
        spec = _BOX_DEFINITIONS[box_id]
        cards_per_pack = int(spec["cards_per_pack"])
        total_cards = sum(spec["initial_pool"].values())
        remaining_cards = sum(pool.values())
        by_rarity: dict[TicketRarity, int] = {"N": 0, "R": 0, "SR": 0, "UR": 0}
        for cid, qty in pool.items():
            if qty > 0 and cid in _YGO_CARD_CATALOG:
                rar: TicketRarity = _YGO_CARD_CATALOG[cid]["rarity"]
                by_rarity[rar] += qty
        return YgoBoxSummary(
            box_id=box_id,
            name=spec["name"],
            pack_cost_gems=int(spec["pack_cost_gems"]),
            cards_per_pack=cards_per_pack,
            remaining_packs=remaining_cards // cards_per_pack,
            total_packs=total_cards // cards_per_pack,
            remaining_by_rarity=by_rarity,
            remaining_pool={k: v for k, v in pool.items() if v > 0},
        )

    def list_boxes(self, user_id: str) -> list[YgoBoxSummary]:
        raw = self._ygo._ensure_profile(user_id)
        self._ensure_economy_fields(raw)
        return [
            self._build_box_summary(bid, raw["boxes"][bid])
            for bid in _BOX_DEFINITIONS
        ]

    def open_box_packs(self, user_id: str, payload: OpenBoxPacksRequest) -> OpenBoxPacksResponse:
        if payload.box_id not in _BOX_DEFINITIONS:
            raise LookupError("La Caja indicada no existe en la tienda.")
        raw = self._ygo._ensure_profile(user_id)
        self._ensure_economy_fields(raw)

        spec = _BOX_DEFINITIONS[payload.box_id]
        pool: dict[str, int] = raw["boxes"][payload.box_id]
        cards_per_pack = int(spec["cards_per_pack"])
        remaining_packs = sum(pool.values()) // cards_per_pack

        if payload.packs_count > remaining_packs:
            raise ValueError(
                f"Solo quedan {remaining_packs} sobre(s) en esta caja. Usa Reset Box para reiniciarla."
            )

        total_cost = int(spec["pack_cost_gems"]) * payload.packs_count
        if int(raw["wallet"]["gems"]) < total_cost:
            raise ValueError(
                f"Necesitas {total_cost} Gemas (tienes {raw['wallet']['gems']})."
            )

        # Expandir pool restante, mezclar y extraer sin reemplazo
        flat_pool: list[str] = []
        for cid, qty in pool.items():
            flat_pool.extend([cid] * qty)
        random.shuffle(flat_pool)

        draw_count = payload.packs_count * cards_per_pack
        drawn_ids = flat_pool[:draw_count]

        pulled_cards: list[dict] = []
        for cid in drawn_ids:
            pool[cid] = max(0, pool.get(cid, 0) - 1)
            raw["collection"][cid] = int(raw["collection"].get(cid, 0)) + 1
            pulled_cards.append(dict(_YGO_CARD_CATALOG[cid]))

        raw["wallet"]["gems"] -= total_cost
        self._ygo._save_state()

        new_remaining_packs = sum(pool.values()) // cards_per_pack
        return OpenBoxPacksResponse(
            box_id=payload.box_id,
            packs_opened=payload.packs_count,
            gems_spent=total_cost,
            pulled_cards=pulled_cards,
            remaining_packs=new_remaining_packs,
            wallet=YgoWallet.model_validate(raw["wallet"]),
        )

    def reset_box(self, user_id: str, box_id: str) -> YgoBoxSummary:
        if box_id not in _BOX_DEFINITIONS:
            raise LookupError("La Caja indicada no existe en la tienda.")
        raw = self._ygo._ensure_profile(user_id)
        self._ensure_economy_fields(raw)
        raw["boxes"][box_id] = dict(_BOX_DEFINITIONS[box_id]["initial_pool"])
        self._ygo._save_state()
        return self._build_box_summary(box_id, raw["boxes"][box_id])

    def redeem_ticket(self, user_id: str, payload: RedeemTicketRequest) -> dict:
        card = _YGO_CARD_CATALOG.get(payload.card_id)
        if not card:
            raise LookupError("La carta indicada no existe en el catálogo.")
        if card["rarity"] != payload.rarity:
            raise ValueError(
                f"La carta '{card['name']}' es rareza {card['rarity']}, no {payload.rarity}."
            )

        raw = self._ygo._ensure_profile(user_id)
        self._ensure_economy_fields(raw)
        available = int(raw["wallet"]["tickets"].get(payload.rarity, 0))
        if available < 1:
            raise ValueError(f"No tienes Tickets {payload.rarity} disponibles.")

        raw["wallet"]["tickets"][payload.rarity] = available - 1
        raw["collection"][payload.card_id] = int(raw["collection"].get(payload.card_id, 0)) + 1
        self._ygo._save_state()
        return {
            "redeemed_card": card,
            "new_copies_owned": raw["collection"][payload.card_id],
            "remaining_tickets": raw["wallet"]["tickets"][payload.rarity],
        }

    def list_card_trader_offers(self, user_id: str) -> list[CardTraderOffer]:
        if not self._ygo.is_feature_unlocked(user_id, "card_trader"):
            raise PermissionError(
                "El Cambiacartas (Card Trader) se desbloquea al alcanzar la Fase 6 en Duel World."
            )
        return list(_CARD_TRADER_OFFERS)

    def buy_card_trader_offer(self, user_id: str, offer_id: str) -> dict:
        if not self._ygo.is_feature_unlocked(user_id, "card_trader"):
            raise PermissionError(
                "El Cambiacartas (Card Trader) se desbloquea al alcanzar la Fase 6 en Duel World."
            )
        offer = next((o for o in _CARD_TRADER_OFFERS if o.offer_id == offer_id), None)
        if not offer:
            raise LookupError("Oferta del Cambiacartas no encontrada.")

        raw = self._ygo._ensure_profile(user_id)
        self._ensure_economy_fields(raw)
        if int(raw["wallet"]["gold"]) < offer.gold_cost:
            raise ValueError(
                f"Necesitas {offer.gold_cost} Oro para esta carta (tienes {raw['wallet']['gold']})."
            )

        raw["wallet"]["gold"] -= offer.gold_cost
        raw["collection"][offer.card_id] = int(raw["collection"].get(offer.card_id, 0)) + 1
        self._ygo._save_state()
        return {
            "offer": offer.model_dump(mode="json"),
            "gold_remaining": raw["wallet"]["gold"],
            "new_copies_owned": raw["collection"][offer.card_id],
        }

    def get_collection_overview(self, user_id: str) -> YgoCollectionOverview:
        raw = self._ygo._ensure_profile(user_id)
        self._ensure_economy_fields(raw)
        max_slots = 6 if self._ygo.is_feature_unlocked(user_id, "extra_deck_slots") else 3
        cards: dict[str, int] = {k: int(v) for k, v in raw["collection"].items() if int(v) > 0}
        decks = [YgoDeckRecord.model_validate(d) for d in raw["decks"].values()]
        return YgoCollectionOverview(
            total_unique_cards=len(cards),
            total_copies=sum(cards.values()),
            max_deck_slots=max_slots,
            cards=cards,
            decks=decks,
        )

    def save_deck(self, user_id: str, payload: YgoDeckSaveRequest) -> YgoDeckRecord:
        raw = self._ygo._ensure_profile(user_id)
        self._ensure_economy_fields(raw)

        max_slots = 6 if self._ygo.is_feature_unlocked(user_id, "extra_deck_slots") else 3
        if payload.deck_id not in raw["decks"] and len(raw["decks"]) >= max_slots:
            raise ValueError(
                f"Alcanzaste el límite de {max_slots} mazos. Sube a Fase 3 para desbloquear más ranuras."
            )

        min_cards, max_cards = (20, 30) if payload.duel_format == "speed_duel" else (40, 60)
        if not (min_cards <= len(payload.card_ids) <= max_cards):
            raise ValueError(
                f"Un mazo de {payload.duel_format} debe tener entre {min_cards} y {max_cards} cartas."
            )

        counts = Counter(payload.card_ids)
        collection: dict[str, int] = raw["collection"]
        for cid, qty in counts.items():
            if cid not in _YGO_CARD_CATALOG:
                raise ValueError(f"La carta '{cid}' no existe en el catálogo.")
            if qty > 3:
                raise ValueError(f"No puedes incluir más de 3 copias de '{cid}' en un mazo.")
            owned = int(collection.get(cid, 0))
            if qty > owned:
                raise ValueError(
                    f"No tienes suficientes copias de '{cid}' (necesitas {qty}, tienes {owned})."
                )

        record = YgoDeckRecord(
            deck_id=payload.deck_id,
            name=payload.name.strip(),
            duel_format=payload.duel_format,
            card_ids=list(payload.card_ids),
            card_count=len(payload.card_ids),
        )
        raw["decks"][payload.deck_id] = record.model_dump(mode="json")
        self._ygo._save_state()
        return record