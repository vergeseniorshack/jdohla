# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
﻿from __future__ import annotations

import random
from collections import Counter

from card_tcg_ia.progression.magic.magic_models import (
    CraftMagicCardRequest,
    MagicCollectionOverview,
    MagicDeckRecord,
    MagicDeckSaveRequest,
    MagicSetSummary,
    MagicWallet,
    MagicWildcardRarity,
    ManaColor,
    OpenMagicPacksRequest,
    OpenMagicPacksResponse,
    WildcardWheelStatus,
)
from card_tcg_ia.progression.magic.magic_service import MagicProgressionService

_MAGIC_CARD_CATALOG: dict[str, dict] = {
    # Comandantes Legendarios / Míticas
    "mtg-nicol-bolas-dragon-god": {
        "card_id": "mtg-nicol-bolas-dragon-god",
        "name": "Nicol Bolas, Dragon-God",
        "rarity": "M",
        "category": "legendary_commander",
        "colors": ["U", "B", "R"],
    },
    "mtg-sheoldred-apocalypse": {
        "card_id": "mtg-sheoldred-apocalypse",
        "name": "Sheoldred, the Apocalypse",
        "rarity": "M",
        "category": "legendary_commander",
        "colors": ["B"],
    },
    "mtg-niv-mizzet-parun": {
        "card_id": "mtg-niv-mizzet-parun",
        "name": "Niv-Mizzet, Parun",
        "rarity": "R",
        "category": "legendary_commander",
        "colors": ["U", "R"],
    },
    # Raras
    "mtg-wrath-of-god": {
        "card_id": "mtg-wrath-of-god",
        "name": "Wrath of God",
        "rarity": "R",
        "category": "instant_sorcery",
        "colors": ["W"],
    },
    "mtg-shivan-dragon": {
        "card_id": "mtg-shivan-dragon",
        "name": "Shivan Dragon",
        "rarity": "R",
        "category": "creature",
        "colors": ["R"],
    },
    "mtg-archmage-charm": {
        "card_id": "mtg-archmage-charm",
        "name": "Archmage's Charm",
        "rarity": "R",
        "category": "instant_sorcery",
        "colors": ["U"],
    },
    # Infrecuentes
    "mtg-counterspell": {
        "card_id": "mtg-counterspell",
        "name": "Counterspell",
        "rarity": "U",
        "category": "instant_sorcery",
        "colors": ["U"],
    },
    "mtg-lightning-strike": {
        "card_id": "mtg-lightning-strike",
        "name": "Lightning Strike",
        "rarity": "U",
        "category": "instant_sorcery",
        "colors": ["R"],
    },
    "mtg-go-for-the-throat": {
        "card_id": "mtg-go-for-the-throat",
        "name": "Go for the Throat",
        "rarity": "U",
        "category": "instant_sorcery",
        "colors": ["B"],
    },
    "mtg-arcane-signet": {
        "card_id": "mtg-arcane-signet",
        "name": "Arcane Signet",
        "rarity": "U",
        "category": "artifact_enchantment",
        "colors": [],
    },
    # Comunes
    "mtg-opt": {
        "card_id": "mtg-opt",
        "name": "Opt",
        "rarity": "C",
        "category": "instant_sorcery",
        "colors": ["U"],
    },
    "mtg-shock": {
        "card_id": "mtg-shock",
        "name": "Shock",
        "rarity": "C",
        "category": "instant_sorcery",
        "colors": ["R"],
    },
    "mtg-duress": {
        "card_id": "mtg-duress",
        "name": "Duress",
        "rarity": "C",
        "category": "instant_sorcery",
        "colors": ["B"],
    },
    "mtg-llanowar-elves": {
        "card_id": "mtg-llanowar-elves",
        "name": "Llanowar Elves",
        "rarity": "C",
        "category": "creature",
        "colors": ["G"],
    },
    "mtg-command-tower": {
        "card_id": "mtg-command-tower",
        "name": "Command Tower",
        "rarity": "C",
        "category": "nonbasic_land",
        "colors": [],
    },
    # Tierras Básicas (copias ilimitadas)
    "mtg-plains": {"card_id": "mtg-plains", "name": "Plains", "rarity": "C", "category": "basic_land", "colors": ["W"]},
    "mtg-island": {"card_id": "mtg-island", "name": "Island", "rarity": "C", "category": "basic_land", "colors": ["U"]},
    "mtg-swamp": {"card_id": "mtg-swamp", "name": "Swamp", "rarity": "C", "category": "basic_land", "colors": ["B"]},
    "mtg-mountain": {"card_id": "mtg-mountain", "name": "Mountain", "rarity": "C", "category": "basic_land", "colors": ["R"]},
    "mtg-forest": {"card_id": "mtg-forest", "name": "Forest", "rarity": "C", "category": "basic_land", "colors": ["G"]},
}

_MAGIC_SETS: dict[str, MagicSetSummary] = {
    "fdn_foundations": MagicSetSummary(
        set_id="fdn_foundations",
        name="Magic: The Gathering — Foundations",
        pack_cost_gold=1000,
        pack_cost_gems=200,
        cards_per_pack=8,
        featured_cards=["mtg-nicol-bolas-dragon-god", "mtg-sheoldred-apocalypse", "mtg-wrath-of-god"],
    ),
    "dsk_duskmourn": MagicSetSummary(
        set_id="dsk_duskmourn",
        name="Duskmourn: House of Horror",
        pack_cost_gold=1000,
        pack_cost_gems=200,
        cards_per_pack=8,
        featured_cards=["mtg-sheoldred-apocalypse", "mtg-niv-mizzet-parun"],
    ),
}

_STARTER_MAGIC_COLLECTION: dict[str, int] = {
    "mtg-niv-mizzet-parun": 1,
    "mtg-shivan-dragon": 2,
    "mtg-counterspell": 4,
    "mtg-lightning-strike": 4,
    "mtg-go-for-the-throat": 2,
    "mtg-arcane-signet": 2,
    "mtg-opt": 4,
    "mtg-shock": 4,
    "mtg-duress": 4,
    "mtg-command-tower": 2,
    "mtg-plains": 50,
    "mtg-island": 50,
    "mtg-swamp": 50,
    "mtg-mountain": 50,
    "mtg-forest": 50,
}


class MagicEconomyAndDeckService:
    """Gestiona Sobres con Wildcard Wheel, Duplicate Protection + Vault, Wildcards y Mazos Standard/Commander."""

    def __init__(self, mtg_service: MagicProgressionService) -> None:
        self._mtg = mtg_service

    def _ensure_economy_fields(self, raw_profile: dict) -> None:
        changed = False
        if "collection" not in raw_profile:
            raw_profile["collection"] = dict(_STARTER_MAGIC_COLLECTION)
            changed = True
        # Acreditar ICRs ganadas antes de inicializar la colección
        pending_icrs = raw_profile.get("pending_icrs", [])
        if pending_icrs:
            for cid in pending_icrs:
                if cid in _MAGIC_CARD_CATALOG:
                    raw_profile["collection"][cid] = int(raw_profile["collection"].get(cid, 0)) + 1
            raw_profile["pending_icrs"] = []
            changed = True
        if "wildcard_wheel" not in raw_profile:
            raw_profile["wildcard_wheel"] = WildcardWheelStatus().model_dump(mode="json")
            changed = True
        if "decks" not in raw_profile:
            raw_profile["decks"] = {}
            changed = True
        if changed:
            self._mtg._save_state()

    def list_sets(self) -> list[MagicSetSummary]:
        return list(_MAGIC_SETS.values())

    def _grant_card_with_duplicate_protection(
        self, raw_profile: dict, card_id: str
    ) -> tuple[bool, float, int]:
        """Devuelve (kept, vault_pct_added, gems_added)."""
        spec = _MAGIC_CARD_CATALOG[card_id]
        owned = int(raw_profile["collection"].get(card_id, 0))
        rarity: MagicWildcardRarity = spec["rarity"]

        if spec["category"] != "basic_land" and owned >= 4:
            if rarity == "C":
                raw_profile["wallet"]["vault_progress_pct"] = round(
                    float(raw_profile["wallet"]["vault_progress_pct"]) + 0.1, 2
                )
                return False, 0.1, 0
            if rarity == "U":
                raw_profile["wallet"]["vault_progress_pct"] = round(
                    float(raw_profile["wallet"]["vault_progress_pct"]) + 0.3, 2
                )
                return False, 0.3, 0
            if rarity == "R":
                raw_profile["wallet"]["gems"] += 20
                return False, 0.0, 20
            raw_profile["wallet"]["gems"] += 40
            return False, 0.0, 40

        raw_profile["collection"][card_id] = owned + 1
        return True, 0.0, 0

    def open_packs(self, user_id: str, payload: OpenMagicPacksRequest) -> OpenMagicPacksResponse:
        if payload.set_id not in _MAGIC_SETS:
            raise LookupError("La expansión de Magic indicada no existe.")
        set_spec = _MAGIC_SETS[payload.set_id]
        raw = self._mtg._ensure_profile(user_id)
        self._ensure_economy_fields(raw)
        wallet = raw["wallet"]

        if payload.payment_method == "gold":
            total_cost = set_spec.pack_cost_gold * payload.packs_count
            if int(wallet["gold"]) < total_cost:
                raise ValueError(f"Necesitas {total_cost} de Oro (tienes {wallet['gold']}).")
            wallet["gold"] -= total_cost
        else:
            total_cost = set_spec.pack_cost_gems * payload.packs_count
            if int(wallet["gems"]) < total_cost:
                raise ValueError(f"Necesitas {total_cost} Gemas (tienes {wallet['gems']}).")
            wallet["gems"] -= total_cost

        commons = [
            cid
            for cid, c in _MAGIC_CARD_CATALOG.items()
            if c["rarity"] == "C" and c["category"] != "basic_land"
        ]
        uncommons = [cid for cid, c in _MAGIC_CARD_CATALOG.items() if c["rarity"] == "U"]
        rares_mythics = [cid for cid, c in _MAGIC_CARD_CATALOG.items() if c["rarity"] in ("R", "M")]

        pulled_cards: list[dict] = []
        wheel_earned: dict[MagicWildcardRarity, int] = {"C": 0, "U": 0, "R": 0, "M": 0}
        total_dup_gems = 0
        total_vault_added = 0.0
        wheel = raw["wildcard_wheel"]

        for _ in range(payload.packs_count):
            # Duplicate protection en slot Raro/Mítico: prioriza las que aún tengan < 4 copias
            non_full_rm = [
                cid for cid in rares_mythics if int(raw["collection"].get(cid, 0)) < 4
            ]
            rm_pick = random.choice(non_full_rm) if non_full_rm else random.choice(rares_mythics)

            pack_ids = random.choices(commons, k=5) + random.choices(uncommons, k=2) + [rm_pick]
            for cid in pack_ids:
                kept, v_add, g_add = self._grant_card_with_duplicate_protection(raw, cid)
                total_vault_added = round(total_vault_added + v_add, 2)
                total_dup_gems += g_add
                entry = dict(_MAGIC_CARD_CATALOG[cid])
                entry["kept_in_collection"] = kept
                entry["vault_pct_added"] = v_add
                entry["gems_added"] = g_add
                pulled_cards.append(entry)

            # Avanzar Wildcard Wheel (cada 6 sobres)
            wheel["packs_opened_total"] = int(wheel["packs_opened_total"]) + 1
            wheel["uncommon_track_progress"] = int(wheel["uncommon_track_progress"]) + 1
            wheel["rare_mythic_track_progress"] = int(wheel["rare_mythic_track_progress"]) + 1

            if int(wheel["uncommon_track_progress"]) >= 6:
                wheel["uncommon_track_progress"] = 0
                wallet["wildcards"]["U"] += 1
                wheel_earned["U"] += 1

            if int(wheel["rare_mythic_track_progress"]) >= 6:
                wheel["rare_mythic_track_progress"] = 0
                if int(wheel["packs_opened_total"]) % 30 == 0:
                    wallet["wildcards"]["M"] += 1
                    wheel_earned["M"] += 1
                else:
                    wallet["wildcards"]["R"] += 1
                    wheel_earned["R"] += 1

        self._mtg._save_state()
        return OpenMagicPacksResponse(
            set_id=payload.set_id,
            packs_opened=payload.packs_count,
            payment_method=payload.payment_method,
            amount_spent=total_cost,
            pulled_cards=pulled_cards,
            wheel_wildcards_earned=wheel_earned,
            duplicate_gems_earned=total_dup_gems,
            vault_progress_added=total_vault_added,
            wildcard_wheel=WildcardWheelStatus.model_validate(wheel),
            wallet=MagicWallet.model_validate(wallet),
        )

    def craft_with_wildcard(self, user_id: str, payload: CraftMagicCardRequest) -> dict:
        if not self._mtg.is_feature_unlocked(user_id, "wildcard_crafting"):
            raise PermissionError(
                "La redención de Comodines (Wildcards) se desbloquea en el Nivel de Chispa 3."
            )
        spec = _MAGIC_CARD_CATALOG.get(payload.card_id)
        if not spec:
            raise LookupError("La carta de Magic indicada no existe en el catálogo.")

        raw = self._mtg._ensure_profile(user_id)
        self._ensure_economy_fields(raw)
        owned = int(raw["collection"].get(payload.card_id, 0))
        if spec["category"] != "basic_land" and owned + payload.copies > 4:
            raise ValueError(
                f"Ya posees {owned} copia(s) de '{spec['name']}' (máximo 4 permitidas)."
            )

        rarity: MagicWildcardRarity = spec["rarity"]
        avail_wc = int(raw["wallet"]["wildcards"].get(rarity, 0))
        if avail_wc < payload.copies:
            raise ValueError(
                f"Necesitas {payload.copies} Comodín(es) '{rarity}' (tienes {avail_wc})."
            )

        raw["wallet"]["wildcards"][rarity] = avail_wc - payload.copies
        raw["collection"][payload.card_id] = owned + payload.copies
        self._mtg._save_state()
        return {
            "crafted_card": spec,
            "copies_crafted": payload.copies,
            "wildcard_rarity_used": rarity,
            "remaining_wildcards": raw["wallet"]["wildcards"][rarity],
            "new_copies_owned": raw["collection"][payload.card_id],
        }

    def open_vault(self, user_id: str) -> dict:
        raw = self._mtg._ensure_profile(user_id)
        self._ensure_economy_fields(raw)
        pct = float(raw["wallet"]["vault_progress_pct"])
        if pct < 100.0:
            raise ValueError(
                f"La Bóveda (The Vault) requiere 100.0% de progreso para abrirse (actual: {pct}%)."
            )
        raw["wallet"]["vault_progress_pct"] = round(pct - 100.0, 2)
        raw["wallet"]["wildcards"]["M"] += 1
        raw["wallet"]["wildcards"]["R"] += 2
        raw["wallet"]["wildcards"]["U"] += 3
        self._mtg._save_state()
        return {
            "vault_opened": True,
            "granted_wildcards": {"M": 1, "R": 2, "U": 3},
            "remaining_vault_pct": raw["wallet"]["vault_progress_pct"],
            "wildcards": raw["wallet"]["wildcards"],
        }

    def get_collection_overview(self, user_id: str) -> MagicCollectionOverview:
        raw = self._mtg._ensure_profile(user_id)
        self._ensure_economy_fields(raw)
        max_slots = 10 if self._mtg.is_feature_unlocked(user_id, "extra_deck_slots") else 4
        cards = {k: int(v) for k, v in raw["collection"].items() if int(v) > 0}
        decks = [MagicDeckRecord.model_validate(d) for d in raw["decks"].values()]
        return MagicCollectionOverview(
            total_unique_cards=len(cards),
            total_copies=sum(cards.values()),
            max_deck_slots=max_slots,
            vault_ready_to_open=float(raw["wallet"]["vault_progress_pct"]) >= 100.0,
            wildcard_wheel=WildcardWheelStatus.model_validate(raw["wildcard_wheel"]),
            cards=cards,
            decks=decks,
        )

    def save_deck(self, user_id: str, payload: MagicDeckSaveRequest) -> MagicDeckRecord:
        raw = self._mtg._ensure_profile(user_id)
        self._ensure_economy_fields(raw)

        max_slots = 10 if self._mtg.is_feature_unlocked(user_id, "extra_deck_slots") else 4
        if payload.deck_id not in raw["decks"] and len(raw["decks"]) >= max_slots:
            raise ValueError(
                f"Alcanzaste el límite de {max_slots} mazos. Sube al Nivel 3 para más ranuras."
            )

        collection: dict[str, int] = raw["collection"]
        detected_colors: set[ManaColor] = set()

        if payload.match_format == "brawl_commander":
            if not self._mtg.is_feature_unlocked(user_id, "brawl_commander_mode"):
                raise PermissionError(
                    "El formato Brawl / Commander se desbloquea en el Nivel de Chispa 6."
                )
            if not payload.commander_id:
                raise ValueError("Debes elegir un Comandante (commander_id) para Brawl / Commander.")
            cmd_spec = _MAGIC_CARD_CATALOG.get(payload.commander_id)
            if not cmd_spec or cmd_spec["category"] != "legendary_commander":
                raise ValueError("El Comandante elegido debe ser una carta Legendaria válida.")
            if payload.sideboard_ids:
                raise ValueError("El formato Brawl / Commander no utiliza banquillo (sideboard).")
            if len(payload.main_deck_ids) != 99:
                raise ValueError(
                    "Un mazo Brawl / Commander debe tener exactamente 99 cartas en biblioteca + 1 Comandante (100 cartas en total)."
                )
            if payload.commander_id in payload.main_deck_ids:
                raise ValueError("El Comandante no puede repetirse dentro de las 99 cartas de la biblioteca.")

            cmd_identity: set[ManaColor] = set(cmd_spec["colors"])
            detected_colors.update(cmd_identity)

            combined_counts = Counter([payload.commander_id] + list(payload.main_deck_ids))
            for cid, qty in combined_counts.items():
                spec = _MAGIC_CARD_CATALOG.get(cid)
                if not spec:
                    raise ValueError(f"La carta '{cid}' no existe en el catálogo de Magic.")
                if spec["category"] != "basic_land" and qty > 1:
                    raise ValueError(
                        f"Regla Singleton violada: '{spec['name']}' tiene {qty} copias (máximo 1 en Brawl / Commander)."
                    )
                card_colors = set(spec["colors"])
                if not card_colors.issubset(cmd_identity):
                    raise ValueError(
                        f"'{spec['name']}' ({sorted(card_colors)}) viola la Identidad de Color de tu Comandante '{cmd_spec['name']}' ({sorted(cmd_identity)})."
                    )
                owned = int(collection.get(cid, 0))
                if qty > owned:
                    raise ValueError(
                        f"No posees suficientes copias de '{spec['name']}' (necesitas {qty}, tienes {owned})."
                    )
            total_main = 100
        else:
            if len(payload.main_deck_ids) < 60:
                raise ValueError("Un mazo Standard debe tener al menos 60 cartas en el mazo principal.")
            if len(payload.sideboard_ids) > 15:
                raise ValueError("El banquillo (sideboard) en Standard no puede superar las 15 cartas.")

            combined_counts = Counter(list(payload.main_deck_ids) + list(payload.sideboard_ids))
            for cid, qty in combined_counts.items():
                spec = _MAGIC_CARD_CATALOG.get(cid)
                if not spec:
                    raise ValueError(f"La carta '{cid}' no existe en el catálogo de Magic.")
                detected_colors.update(spec["colors"])
                if spec["category"] != "basic_land" and qty > 4:
                    raise ValueError(
                        f"No puedes incluir más de 4 copias combinadas (mazo + banquillo) de '{spec['name']}'."
                    )
                owned = int(collection.get(cid, 0))
                if qty > owned:
                    raise ValueError(
                        f"No posees suficientes copias de '{spec['name']}' (necesitas {qty}, tienes {owned})."
                    )
            total_main = len(payload.main_deck_ids)

        record = MagicDeckRecord(
            deck_id=payload.deck_id,
            name=payload.name.strip(),
            match_format=payload.match_format,
            commander_id=payload.commander_id if payload.match_format == "brawl_commander" else None,
            main_deck_ids=list(payload.main_deck_ids),
            sideboard_ids=list(payload.sideboard_ids),
            total_main_count=total_main,
            sideboard_count=len(payload.sideboard_ids),
            color_identity=sorted(detected_colors),  # type: ignore[arg-type]
        )
        raw["decks"][payload.deck_id] = record.model_dump(mode="json")
        self._mtg._save_state()
        return record