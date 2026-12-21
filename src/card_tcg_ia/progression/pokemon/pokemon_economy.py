# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
﻿from __future__ import annotations

import random
from collections import Counter

from card_tcg_ia.progression.pokemon.pokemon_models import (
    CraftPokemonCardRequest,
    OpenPokemonPacksRequest,
    OpenPokemonPacksResponse,
    PokemonCardRarity,
    PokemonCollectionOverview,
    PokemonDeckRecord,
    PokemonDeckSaveRequest,
    PokemonExpansionSummary,
    PokemonWallet,
    WonderPickBoard,
    WonderPickExecuteRequest,
)
from card_tcg_ia.progression.pokemon.pokemon_service import PokemonProgressionService

_CRAFT_COST_BY_RARITY: dict[PokemonCardRarity, int] = {
    "C": 40,
    "U": 100,
    "R": 400,
    "EX": 600,
    "SIR": 1250,
}

_DUST_VALUE_BY_RARITY: dict[PokemonCardRarity, int] = {
    "C": 20,
    "U": 40,
    "R": 100,
    "EX": 250,
    "SIR": 400,
}

_POKEMON_CARD_CATALOG: dict[str, dict] = {
    "pkm-charizard-ex": {
        "card_id": "pkm-charizard-ex",
        "name": "Charizard ex (Tera)",
        "rarity": "EX",
        "category": "evolution_pokemon",
    },
    "pkm-pikachu-ex": {
        "card_id": "pkm-pikachu-ex",
        "name": "Pikachu ex (Stellar)",
        "rarity": "SIR",
        "category": "basic_pokemon",
    },
    "pkm-mewtwo-ex": {
        "card_id": "pkm-mewtwo-ex",
        "name": "Mewtwo ex",
        "rarity": "EX",
        "category": "basic_pokemon",
    },
    "pkm-charmeleon": {
        "card_id": "pkm-charmeleon",
        "name": "Charmeleon",
        "rarity": "U",
        "category": "evolution_pokemon",
    },
    "pkm-charmander": {
        "card_id": "pkm-charmander",
        "name": "Charmander",
        "rarity": "C",
        "category": "basic_pokemon",
    },
    "pkm-pikachu": {
        "card_id": "pkm-pikachu",
        "name": "Pikachu",
        "rarity": "C",
        "category": "basic_pokemon",
    },
    "pkm-raichu": {
        "card_id": "pkm-raichu",
        "name": "Raichu",
        "rarity": "R",
        "category": "evolution_pokemon",
    },
    "pkm-eevee": {
        "card_id": "pkm-eevee",
        "name": "Eevee",
        "rarity": "C",
        "category": "basic_pokemon",
    },
    "pkm-prof-research": {
        "card_id": "pkm-prof-research",
        "name": "Professor's Research",
        "rarity": "U",
        "category": "trainer",
    },
    "pkm-boss-orders": {
        "card_id": "pkm-boss-orders",
        "name": "Boss's Orders",
        "rarity": "R",
        "category": "trainer",
    },
    "pkm-ultra-ball": {
        "card_id": "pkm-ultra-ball",
        "name": "Ultra Ball",
        "rarity": "C",
        "category": "trainer",
    },
    "pkm-rare-candy": {
        "card_id": "pkm-rare-candy",
        "name": "Rare Candy",
        "rarity": "U",
        "category": "trainer",
    },
    "pkm-poke-ball": {
        "card_id": "pkm-poke-ball",
        "name": "Poké Ball",
        "rarity": "C",
        "category": "trainer",
    },
    "pkm-energy-fire": {
        "card_id": "pkm-energy-fire",
        "name": "Basic Fire Energy",
        "rarity": "C",
        "category": "basic_energy",
    },
    "pkm-energy-lightning": {
        "card_id": "pkm-energy-lightning",
        "name": "Basic Lightning Energy",
        "rarity": "C",
        "category": "basic_energy",
    },
}

_EXPANSIONS: dict[str, PokemonExpansionSummary] = {
    "sv_stellar_crown": PokemonExpansionSummary(
        expansion_id="sv_stellar_crown",
        name="Scarlet & Violet — Stellar Crown",
        pack_cost_crystals=100,
        pack_cost_hourglasses=12,
        cards_per_pack=5,
        featured_cards=["pkm-pikachu-ex", "pkm-charizard-ex", "pkm-boss-orders"],
    ),
    "genetic_apex": PokemonExpansionSummary(
        expansion_id="genetic_apex",
        name="Genetic Apex (Pocket Expansion)",
        pack_cost_crystals=100,
        pack_cost_hourglasses=12,
        cards_per_pack=5,
        featured_cards=["pkm-mewtwo-ex", "pkm-charizard-ex", "pkm-raichu"],
    ),
}

_WONDER_PICK_BOARDS: dict[str, WonderPickBoard] = {
    "wp-charizard-showcase": WonderPickBoard(
        board_id="wp-charizard-showcase",
        trainer_alias="ChampionLeon",
        hourglass_cost=12,
        candidate_cards=[
            _POKEMON_CARD_CATALOG["pkm-charizard-ex"],
            _POKEMON_CARD_CATALOG["pkm-charmander"],
            _POKEMON_CARD_CATALOG["pkm-rare-candy"],
            _POKEMON_CARD_CATALOG["pkm-prof-research"],
            _POKEMON_CARD_CATALOG["pkm-ultra-ball"],
        ],
    ),
    "wp-pikachu-showcase": WonderPickBoard(
        board_id="wp-pikachu-showcase",
        trainer_alias="RedPallet",
        hourglass_cost=12,
        candidate_cards=[
            _POKEMON_CARD_CATALOG["pkm-pikachu-ex"],
            _POKEMON_CARD_CATALOG["pkm-pikachu"],
            _POKEMON_CARD_CATALOG["pkm-raichu"],
            _POKEMON_CARD_CATALOG["pkm-poke-ball"],
            _POKEMON_CARD_CATALOG["pkm-boss-orders"],
        ],
    ),
}

_STARTER_POKEMON_COLLECTION: dict[str, int] = {
    "pkm-charmander": 4,
    "pkm-charmeleon": 3,
    "pkm-charizard-ex": 2,
    "pkm-pikachu": 4,
    "pkm-raichu": 2,
    "pkm-eevee": 4,
    "pkm-prof-research": 4,
    "pkm-boss-orders": 2,
    "pkm-ultra-ball": 4,
    "pkm-rare-candy": 4,
    "pkm-poke-ball": 4,
    "pkm-energy-fire": 30,
    "pkm-energy-lightning": 30,
}


class PokemonEconomyAndDeckService:
    """Gestiona Sobres con conversión de duplicados >4, Crafting, Wonder Pick y Mazos Pokémon."""

    def __init__(self, pkm_service: PokemonProgressionService) -> None:
        self._pkm = pkm_service

    def _ensure_economy_fields(self, raw_profile: dict) -> None:
        changed = False
        if "collection" not in raw_profile:
            raw_profile["collection"] = dict(_STARTER_POKEMON_COLLECTION)
            changed = True
        if "decks" not in raw_profile:
            raw_profile["decks"] = {}
            changed = True
        if changed:
            self._pkm._save_state()

    def _grant_card_or_convert_excess(self, raw_profile: dict, card_id: str) -> tuple[bool, int]:
        """Agrega carta a colección o convierte en Trade Credits si ya posee 4 copias (no aplica a Energía Básica)."""
        spec = _POKEMON_CARD_CATALOG[card_id]
        owned = int(raw_profile["collection"].get(card_id, 0))
        if spec["category"] != "basic_energy" and owned >= 4:
            rarity: PokemonCardRarity = spec["rarity"]
            dust = _DUST_VALUE_BY_RARITY[rarity]
            raw_profile["wallet"]["trade_credits"] += dust
            return False, dust

        raw_profile["collection"][card_id] = owned + 1
        return True, 0

    def list_expansions(self) -> list[PokemonExpansionSummary]:
        return list(_EXPANSIONS.values())

    def open_booster_packs(
        self, user_id: str, payload: OpenPokemonPacksRequest
    ) -> OpenPokemonPacksResponse:
        exp = _EXPANSIONS.get(payload.expansion_id)
        if not exp:
            raise LookupError("La expansión de Pokémon indicada no existe.")

        raw = self._pkm._ensure_profile(user_id)
        self._ensure_economy_fields(raw)
        wallet = raw["wallet"]

        if payload.payment_method == "crystals":
            total_cost = exp.pack_cost_crystals * payload.packs_count
            if int(wallet["crystals"]) < total_cost:
                raise ValueError(
                    f"Necesitas {total_cost} Cristales (tienes {wallet['crystals']})."
                )
            wallet["crystals"] -= total_cost
        else:
            total_cost = exp.pack_cost_hourglasses * payload.packs_count
            if int(wallet["pack_hourglasses"]) < total_cost:
                raise ValueError(
                    f"Necesitas {total_cost} Pack Hourglasses (tienes {wallet['pack_hourglasses']})."
                )
            wallet["pack_hourglasses"] -= total_cost

        common_pool = [
            cid
            for cid, c in _POKEMON_CARD_CATALOG.items()
            if c["rarity"] in ("C", "U") and c["category"] != "basic_energy"
        ]
        hit_pool = [
            cid for cid, c in _POKEMON_CARD_CATALOG.items() if c["rarity"] in ("R", "EX", "SIR")
        ]

        pulled_cards: list[dict] = []
        total_auto_credits = 0
        for _ in range(payload.packs_count):
            pack_ids = random.choices(common_pool, k=4) + [random.choice(hit_pool)]
            for cid in pack_ids:
                kept, dust = self._grant_card_or_convert_excess(raw, cid)
                total_auto_credits += dust
                entry = dict(_POKEMON_CARD_CATALOG[cid])
                entry["converted_to_credits"] = not kept
                entry["credits_granted"] = dust
                pulled_cards.append(entry)

        self._pkm._save_state()
        return OpenPokemonPacksResponse(
            expansion_id=payload.expansion_id,
            packs_opened=payload.packs_count,
            payment_method=payload.payment_method,
            amount_spent=total_cost,
            pulled_cards=pulled_cards,
            auto_converted_credits=total_auto_credits,
            wallet=PokemonWallet.model_validate(wallet),
        )

    def craft_card(self, user_id: str, payload: CraftPokemonCardRequest) -> dict:
        if not self._pkm.is_feature_unlocked(user_id, "card_crafting"):
            raise PermissionError(
                "La fabricación con Trade Credits se desbloquea en el Nivel de Entrenador 3."
            )
        card = _POKEMON_CARD_CATALOG.get(payload.card_id)
        if not card:
            raise LookupError("La carta Pokémon indicada no existe en el catálogo.")

        raw = self._pkm._ensure_profile(user_id)
        self._ensure_economy_fields(raw)

        owned = int(raw["collection"].get(payload.card_id, 0))
        if card["category"] != "basic_energy" and owned + payload.copies > 4:
            raise ValueError(
                f"Ya posees {owned} copia(s) de '{card['name']}' (máximo 4 permitidas)."
            )

        rarity: PokemonCardRarity = card["rarity"]
        total_cost = _CRAFT_COST_BY_RARITY[rarity] * payload.copies
        if int(raw["wallet"]["trade_credits"]) < total_cost:
            raise ValueError(
                f"Necesitas {total_cost} Trade Credits (tienes {raw['wallet']['trade_credits']})."
            )

        raw["wallet"]["trade_credits"] -= total_cost
        raw["collection"][payload.card_id] = owned + payload.copies
        self._pkm._save_state()
        return {
            "crafted_card": card,
            "copies_crafted": payload.copies,
            "credits_spent": total_cost,
            "new_copies_owned": raw["collection"][payload.card_id],
            "remaining_trade_credits": raw["wallet"]["trade_credits"],
        }

    def list_wonder_picks(self, user_id: str) -> list[WonderPickBoard]:
        if not self._pkm.is_feature_unlocked(user_id, "wonder_pick"):
            raise PermissionError(
                "La Elección Mágica (Wonder Pick) se desbloquea en el Nivel de Entrenador 6."
            )
        return list(_WONDER_PICK_BOARDS.values())

    def execute_wonder_pick(self, user_id: str, payload: WonderPickExecuteRequest) -> dict:
        if not self._pkm.is_feature_unlocked(user_id, "wonder_pick"):
            raise PermissionError(
                "La Elección Mágica (Wonder Pick) se desbloquea en el Nivel de Entrenador 6."
            )
        board = _WONDER_PICK_BOARDS.get(payload.board_id)
        if not board:
            raise LookupError("Tablero de Wonder Pick no encontrado.")

        raw = self._pkm._ensure_profile(user_id)
        self._ensure_economy_fields(raw)
        if int(raw["wallet"]["pack_hourglasses"]) < board.hourglass_cost:
            raise ValueError(
                f"Necesitas {board.hourglass_cost} Pack Hourglasses para este Wonder Pick."
            )

        raw["wallet"]["pack_hourglasses"] -= board.hourglass_cost
        shuffled = list(board.candidate_cards)
        random.shuffle(shuffled)
        picked = shuffled[payload.chosen_slot]
        kept, dust = self._grant_card_or_convert_excess(raw, picked["card_id"])
        self._pkm._save_state()
        return {
            "board_id": board.board_id,
            "chosen_slot": payload.chosen_slot,
            "picked_card": picked,
            "kept_in_collection": kept,
            "auto_converted_credits": dust,
            "remaining_hourglasses": raw["wallet"]["pack_hourglasses"],
        }

    def get_collection_overview(self, user_id: str) -> PokemonCollectionOverview:
        raw = self._pkm._ensure_profile(user_id)
        self._ensure_economy_fields(raw)
        max_slots = 8 if self._pkm.is_feature_unlocked(user_id, "extra_deck_slots") else 4
        cards = {k: int(v) for k, v in raw["collection"].items() if int(v) > 0}
        decks = [PokemonDeckRecord.model_validate(d) for d in raw["decks"].values()]
        return PokemonCollectionOverview(
            total_unique_cards=len(cards),
            total_copies=sum(cards.values()),
            max_deck_slots=max_slots,
            cards=cards,
            decks=decks,
        )

    def save_deck(self, user_id: str, payload: PokemonDeckSaveRequest) -> PokemonDeckRecord:
        raw = self._pkm._ensure_profile(user_id)
        self._ensure_economy_fields(raw)

        max_slots = 8 if self._pkm.is_feature_unlocked(user_id, "extra_deck_slots") else 4
        if payload.deck_id not in raw["decks"] and len(raw["decks"]) >= max_slots:
            raise ValueError(
                f"Alcanzaste el límite de {max_slots} mazos Pokémon. Sube a Nivel 3 para más ranuras."
            )

        required_size = 60 if payload.match_format == "standard" else 20
        max_copies_per_card = 4 if payload.match_format == "standard" else 2

        if len(payload.card_ids) != required_size:
            raise ValueError(
                f"Un mazo Pokémon en formato '{payload.match_format}' debe tener exactamente {required_size} cartas."
            )

        counts = Counter(payload.card_ids)
        collection: dict[str, int] = raw["collection"]
        basic_pokemon_count = 0

        for cid, qty in counts.items():
            spec = _POKEMON_CARD_CATALOG.get(cid)
            if not spec:
                raise ValueError(f"La carta '{cid}' no existe en el catálogo de Pokémon.")
            if spec["category"] == "basic_pokemon":
                basic_pokemon_count += qty
            if spec["category"] != "basic_energy" and qty > max_copies_per_card:
                raise ValueError(
                    f"Máximo {max_copies_per_card} copias permitidas de '{spec['name']}' en formato {payload.match_format}."
                )
            owned = int(collection.get(cid, 0))
            if qty > owned:
                raise ValueError(
                    f"No posees suficientes copias de '{spec['name']}' (necesitas {qty}, tienes {owned})."
                )

        if basic_pokemon_count < 1:
            raise ValueError("Todo mazo de Pokémon TCG debe incluir al menos 1 Pokémon Básico.")

        record = PokemonDeckRecord(
            deck_id=payload.deck_id,
            name=payload.name.strip(),
            match_format=payload.match_format,
            card_ids=list(payload.card_ids),
            card_count=len(payload.card_ids),
            basic_pokemon_count=basic_pokemon_count,
        )
        raw["decks"][payload.deck_id] = record.model_dump(mode="json")
        self._pkm._save_state()
        return record