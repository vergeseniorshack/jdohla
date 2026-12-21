# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
﻿import json
import re
from pathlib import Path
from typing import Any

from card_tcg_ia.plugins.magic.catalog import MagicCatalogClient
from card_tcg_ia.plugins.magic.rules_and_decks import (
    DeckValidationResult as MagicDeckValidationResult,
    get_starting_life_for_format,
    validate_magic_deck,
)
from card_tcg_ia.plugins.pokemon.catalog import (
    DeckValidationResult,
    PokemonCatalogClient,
    validate_pokemon_deck,
)
from card_tcg_ia.plugins.duel_monsters.ygo_catalog import YGOCatalogClient

_PTCG_LIVE_SUFFIX_RE = re.compile(r"^(.+?)\s+([A-Z]{2,4}(?:-[A-Z]{2})?)\s+(\d+[A-Za-z]?)$")


class PlayerHubService:
    """Hub unificado multi-TCG: colección/mazos (YGO + Pokémon + Magic), catálogos, estadísticas y torneos."""

    def __init__(
        self,
        hub_dir: str | Path = ".cache/ygo/hub",
        catalog: YGOCatalogClient | None = None,
        pokemon_catalog: PokemonCatalogClient | None = None,
        magic_catalog: MagicCatalogClient | None = None,
    ) -> None:
        self.hub_dir = Path(hub_dir)
        self.hub_dir.mkdir(parents=True, exist_ok=True)
        self.profile_file = self.hub_dir / "player_profile.json"
        self.tournaments_file = self.hub_dir / "tournaments.json"
        self.catalog = catalog or YGOCatalogClient()
        self.pokemon_catalog = pokemon_catalog or PokemonCatalogClient()
        self.magic_catalog = magic_catalog or MagicCatalogClient()
        self.data = self._load_profile()
        self.tournaments = self._load_tournaments()

    def _default_profile(self) -> dict[str, Any]:
        return {
            "player_id": "duelist_1",
            "username": "Duelista",
            "region": "Nacional",
            "favorite_platform": "Master Duel / Pokémon TCG Live",
            "collection": {},
            "decks": {},
            "match_history": [],
        }

    def _load_profile(self) -> dict[str, Any]:
        if self.profile_file.exists():
            try:
                loaded = json.loads(self.profile_file.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    base = self._default_profile()
                    base.update(loaded)
                    return base
            except Exception:
                pass
        profile = self._default_profile()
        self._save_profile(profile)
        return profile

    def _save_profile(self, profile: dict[str, Any] | None = None) -> None:
        target = profile if profile is not None else self.data
        self.profile_file.write_text(json.dumps(target, indent=2, ensure_ascii=False), encoding="utf-8")

    def _load_tournaments(self) -> list[dict[str, Any]]:
        if self.tournaments_file.exists():
            try:
                loaded = json.loads(self.tournaments_file.read_text(encoding="utf-8"))
                if isinstance(loaded, list):
                    return loaded
            except Exception:
                pass
        sample = [
            {
                "tournament_id": "nat-open-2026",
                "tcg_id": "duel_monsters",
                "name": "Campeonato Nacional Clasificatorio",
                "scope": "nacional",
                "format": "TCG / Master Duel",
                "status": "en_curso",
                "rounds": [
                    {
                        "round_number": 1,
                        "table": 12,
                        "opponent": "Kaito_MD",
                        "result": "W",
                        "score": "2-1",
                    }
                ],
                "standings": [
                    {"rank": 1, "player": "Duelista", "points": 3, "record": "1-0-0"},
                    {"rank": 2, "player": "Kaito_MD", "points": 0, "record": "0-1-0"},
                ],
            },
            {
                "tournament_id": "pkmn-league-cup-2026",
                "tcg_id": "pokemon",
                "name": "Pokémon League Cup & Regional Qualifier",
                "scope": "internacional",
                "format": "Standard (H-on)",
                "status": "programado",
                "rounds": [],
                "standings": [],
            },
        ]
        self._save_tournaments(sample)
        return sample

    def _save_tournaments(self, tournaments: list[dict[str, Any]] | None = None) -> None:
        target = tournaments if tournaments is not None else self.tournaments
        self.tournaments_file.write_text(
            json.dumps(target, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    def update_profile(
        self,
        username: str | None = None,
        region: str | None = None,
        favorite_platform: str | None = None,
    ) -> dict[str, Any]:
        if username:
            self.data["username"] = username.strip()
        if region:
            self.data["region"] = region.strip()
        if favorite_platform:
            self.data["favorite_platform"] = favorite_platform.strip()
        self._save_profile()
        return self.data

    def add_to_collection(
        self,
        card_name: str,
        qty: int = 1,
        source: str = "mobile_import",
        tcg_id: str = "duel_monsters",
    ) -> dict[str, Any]:
        key = card_name.strip()
        if not key or qty <= 0:
            return self.data["collection"]
        current = self.data["collection"].get(key) or {
            "name": key,
            "qty": 0,
            "tcg_id": tcg_id,
            "sources": [],
        }
        current["qty"] = int(current.get("qty", 0)) + int(qty)
        current.setdefault("tcg_id", tcg_id)
        if source not in current["sources"]:
            current["sources"].append(source)
        self.data["collection"][key] = current
        self._save_profile()
        return self.data["collection"]

    def import_decklist_text(
        self,
        deck_name: str,
        raw_text: str,
        source: str = "mobile_export",
        add_missing_to_collection: bool = True,
        tcg_id: str = "duel_monsters",
    ) -> dict[str, Any]:
        """Importa listas de mazo tanto de Yu-Gi-Oh! ('3x Dark Magician'), Pokémon ('4 Pikachu ex SVI 57') como de Magic."""
        entries: list[dict[str, Any]] = []
        section_headers = {"pokémon:", "pokemon:", "trainer:", "entrenador:", "energy:", "energía:", "total cards:"}

        for raw_line in raw_text.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or line.startswith("//"):
                continue
            if any(line.lower().startswith(h) for h in section_headers):
                continue

            qty = 1
            rest = line
            parts = line.split(maxsplit=1)
            if len(parts) == 2 and parts[0].lower().endswith("x") and parts[0][:-1].isdigit():
                qty = max(1, int(parts[0][:-1]))
                rest = parts[1].strip()
            elif len(parts) == 2 and parts[0].isdigit():
                qty = max(1, int(parts[0]))
                rest = parts[1].strip()

            set_code: str | None = None
            collector_number: str | None = None
            card_name = rest

            if tcg_id == "pokemon":
                match = _PTCG_LIVE_SUFFIX_RE.match(rest)
                if match:
                    card_name = match.group(1).strip()
                    set_code = match.group(2).strip()
                    collector_number = match.group(3).strip()

            entry: dict[str, Any] = {"name": card_name, "qty": qty}
            if set_code:
                entry["set_code"] = set_code
            if collector_number:
                entry["number"] = collector_number
            entries.append(entry)

            if add_missing_to_collection:
                self.add_to_collection(card_name=card_name, qty=qty, source=source, tcg_id=tcg_id)

        deck_obj = {
            "name": deck_name.strip() or "Mazo Importado",
            "tcg_id": tcg_id,
            "source": source,
            "cards": entries,
            "total_cards": sum(e["qty"] for e in entries),
        }
        self.data["decks"][deck_obj["name"]] = deck_obj
        self._save_profile()
        return deck_obj

    def record_match(
        self,
        opponent: str,
        won: bool,
        tournament_id: str | None = None,
        notes: str = "",
        tcg_id: str = "duel_monsters",
    ) -> dict[str, Any]:
        entry = {
            "opponent": opponent,
            "result": "W" if won else "L",
            "tcg_id": tcg_id,
            "tournament_id": tournament_id,
            "notes": notes,
        }
        self.data["match_history"].append(entry)
        self._save_profile()
        return entry

    def record_magic_match_from_state(
        self,
        state: Any,
        opponent: str,
        won: bool,
        tournament_id: str | None = None,
        notes: str = "",
    ) -> dict[str, Any]:
        """Registra una partida de Magic en el historial incluyendo las vidas finales si están disponibles."""
        life_summary = ""
        players = getattr(state, "players", None)
        if isinstance(players, dict):
            parts = [
                f"{p.name}={p.resources.get('life', 20)}"
                for p in players.values()
                if hasattr(p, "resources") and "life" in p.resources
            ]
            if parts:
                life_summary = f"Vidas finales: {', '.join(parts)}"
        combined_notes = f"{notes} | {life_summary}".strip(" |") if (notes or life_summary) else ""
        return self.record_match(
            opponent=opponent,
            won=won,
            tournament_id=tournament_id,
            notes=combined_notes,
            tcg_id="magic",
        )

    def add_tournament_round(
        self,
        tournament_id: str,
        round_number: int,
        opponent: str,
        result: str,
        score: str = "",
        table: int | None = None,
    ) -> dict[str, Any] | None:
        res_upper = result.upper()
        if res_upper not in ("W", "L", "D"):
            return None

        for t in self.tournaments:
            if t.get("tournament_id") == tournament_id:
                rounds = t.setdefault("rounds", [])
                rounds.append(
                    {
                        "round_number": int(round_number),
                        "table": table,
                        "opponent": opponent,
                        "result": res_upper,
                        "score": score,
                    }
                )
                self._recompute_standings(t, self.data.get("username", "Duelista"))
                self._save_tournaments()
                return t
        return None

    def _recompute_standings(self, tournament: dict[str, Any], main_player: str) -> None:
        stats: dict[str, dict[str, int]] = {
            main_player: {"points": 0, "w": 0, "l": 0, "d": 0}
        }
        for r in tournament.get("rounds", []):
            opp = r.get("opponent") or "Rival"
            stats.setdefault(opp, {"points": 0, "w": 0, "l": 0, "d": 0})
            res = r.get("result")
            if res == "W":
                stats[main_player]["points"] += 3
                stats[main_player]["w"] += 1
                stats[opp]["l"] += 1
            elif res == "L":
                stats[opp]["points"] += 3
                stats[opp]["w"] += 1
                stats[main_player]["l"] += 1
            elif res == "D":
                stats[main_player]["points"] += 1
                stats[main_player]["d"] += 1
                stats[opp]["points"] += 1
                stats[opp]["d"] += 1

        ordered = sorted(
            stats.items(),
            key=lambda item: (-item[1]["points"], -item[1]["w"], item[0]),
        )
        tournament["standings"] = [
            {
                "rank": idx,
                "player": name,
                "points": st["points"],
                "record": f"{st['w']}-{st['l']}-{st['d']}",
            }
            for idx, (name, st) in enumerate(ordered, start=1)
        ]

    def get_player_stats(self, tcg_id: str | None = None) -> dict[str, Any]:
        history = self.data.get("match_history", [])
        if tcg_id:
            history = [m for m in history if m.get("tcg_id", "duel_monsters") == tcg_id]
        total = len(history)
        wins = sum(1 for m in history if m.get("result") == "W")
        losses = sum(1 for m in history if m.get("result") == "L")
        winrate = round((wins / total) * 100, 1) if total > 0 else 0.0
        unique_collection_cards = len(self.data.get("collection", {}))
        total_collection_copies = sum(
            int(v.get("qty", 0)) for v in self.data.get("collection", {}).values()
        )
        return {
            "username": self.data.get("username"),
            "region": self.data.get("region"),
            "favorite_platform": self.data.get("favorite_platform"),
            "tcg_filter": tcg_id or "all",
            "total_matches": total,
            "wins": wins,
            "losses": losses,
            "winrate_pct": winrate,
            "decks_count": len(self.data.get("decks", {})),
            "unique_collection_cards": unique_collection_cards,
            "total_collection_copies": total_collection_copies,
        }

    def enrich_deck(self, deck_name: str, download_art: bool = False) -> list[dict[str, Any]]:
        """Cruza las cartas del mazo con el catálogo correspondiente (YGOPRODeck, Pokémon TCG API o Scryfall)."""
        deck = self.data.get("decks", {}).get(deck_name)
        if not deck:
            return []

        deck_tcg = deck.get("tcg_id", "duel_monsters")
        enriched: list[dict[str, Any]] = []

        if deck_tcg == "pokemon":
            for entry in deck.get("cards", []):
                cname = entry.get("name", "")
                matches = self.pokemon_catalog.search_cards(name=cname, page_size=5)
                card_obj = matches[0] if matches else None
                img_path = None
                if card_obj and download_art:
                    saved = self.pokemon_catalog.download_card_image(card_obj)
                    img_path = str(saved) if saved else None
                enriched.append(
                    {
                        "name": cname,
                        "qty": entry.get("qty", 1),
                        "tcg_id": "pokemon",
                        "found_in_catalog": card_obj is not None,
                        "type": card_obj.card_type if card_obj else "Desconocido",
                        "subtype": card_obj.card_subtype if card_obj else None,
                        "hp": card_obj.metadata.get("hp") if card_obj else None,
                        "regulation_mark": card_obj.metadata.get("regulation_mark") if card_obj else None,
                        "image_url": (card_obj.metadata.get("images") or {}).get("small") if card_obj else None,
                        "local_image": img_path,
                    }
                )
            return enriched

        if deck_tcg == "magic":
            for entry in deck.get("cards", []):
                cname = entry.get("name", "")
                try:
                    card_data: dict[str, Any] | None = self.magic_catalog.get_card_by_name(cname)
                except Exception:
                    card_data = None
                enriched.append(
                    {
                        "name": cname,
                        "qty": entry.get("qty", 1),
                        "tcg_id": "magic",
                        "found_in_catalog": bool(card_data),
                        "type": card_data.get("type_line") if card_data else "Desconocido",
                        "mana_cost": card_data.get("mana_cost") if card_data else None,
                        "cmc": card_data.get("cmc") if card_data else None,
                        "power": card_data.get("power") if card_data else None,
                        "toughness": card_data.get("toughness") if card_data else None,
                    }
                )
            return enriched

        for entry in deck.get("cards", []):
            cname = entry.get("name", "")
            matches = self.catalog.search_cards(name=cname)
            if not matches:
                matches = self.catalog.search_cards(fname=cname)
            raw_card = matches[0] if matches else None
            img_path = None
            if raw_card and download_art:
                saved = self.catalog.download_card_image(raw_card)
                img_path = str(saved) if saved else None
            enriched.append(
                {
                    "name": cname,
                    "qty": entry.get("qty", 1),
                    "tcg_id": "duel_monsters",
                    "found_in_catalog": raw_card is not None,
                    "type": raw_card.get("type") if raw_card else "Desconocido",
                    "atk": raw_card.get("atk") if raw_card else None,
                    "def": raw_card.get("def") if raw_card else None,
                    "level": raw_card.get("level") if raw_card else None,
                    "image_url": (raw_card.get("card_images") or [{}])[0].get("image_url") if raw_card else None,
                    "local_image": img_path,
                }
            )
        return enriched

    def validate_hub_pokemon_deck(self, deck_name: str, format_name: str = "standard") -> DeckValidationResult | None:
        """Expande un mazo Pokémon guardado en el Hub usando el catálogo y valida sus 60 cartas."""
        deck = self.data.get("decks", {}).get(deck_name)
        if not deck or deck.get("tcg_id") != "pokemon":
            return None
        expanded_cards = []
        for entry in deck.get("cards", []):
            cname = entry.get("name", "")
            qty = int(entry.get("qty", 1))
            matches = self.pokemon_catalog.search_cards(name=cname, page_size=1)
            if matches:
                for _ in range(qty):
                    expanded_cards.append(matches[0].model_copy(deep=True))
        return validate_pokemon_deck(expanded_cards, format_name=format_name)

    def validate_hub_magic_deck(
        self,
        deck_name: str,
        format_name: str = "standard",
        commanders: list[str] | None = None,
    ) -> MagicDeckValidationResult | None:
        """Valida un mazo de Magic guardado en el Hub según el formato indicado."""
        deck = self.data.get("decks", {}).get(deck_name)
        if not deck or deck.get("tcg_id") != "magic":
            return None
        main_deck: list[str] = []
        for entry in deck.get("cards", []):
            cname = str(entry.get("name", "")).strip()
            qty = max(1, int(entry.get("qty", 1)))
            if cname:
                main_deck.extend([cname] * qty)
        return validate_magic_deck(
            main_deck=main_deck,
            format_name=format_name,
            commanders=commanders,
        )
    
    def sync_hub_magic_deck(
        self, deck_name: str, force_refresh: bool = False
    ) -> dict[str, Any]:
        """Sincroniza todas las cartas únicas de un mazo de Magic desde Scryfall hacia la caché."""
        deck = self.data.get("decks", {}).get(deck_name)
        if not deck or deck.get("tcg_id") != "magic":
            return {"synced": False, "reason": "deck_not_found_or_not_magic", "cards_synced": 0, "errors": []}

        unique_names: list[str] = []
        seen: set[str] = set()
        for entry in deck.get("cards", []):
            cname = str(entry.get("name", "")).strip()
            key = cname.lower()
            if cname and key not in seen:
                seen.add(key)
                unique_names.append(cname)

        synced_count = 0
        errors: list[dict[str, str]] = []
        for cname in unique_names:
            try:
                self.magic_catalog.get_card_by_name(cname, force_refresh=force_refresh)
                synced_count += 1
            except Exception as exc:
                errors.append({"name": cname, "error": str(exc)})

        return {
            "synced": len(errors) == 0,
            "deck_name": deck_name,
            "unique_cards": len(unique_names),
            "cards_synced": synced_count,
            "errors": errors,
        }

    def starting_life_for_magic_format(
        self, format_name: str = "standard", multiplayer: bool = False
    ) -> int:
        return get_starting_life_for_format(format_name=format_name, multiplayer=multiplayer)

    def build_unified_overview(self, sync_db: bool = True) -> dict[str, Any]:
        """Devuelve en una sola estructura perfil, estadísticas, mazos, catálogos y torneos."""
        db_status = self.catalog.sync_if_updated() if sync_db else {"updated": False}
        return {
            "db_status": db_status,
            "player_stats": self.get_player_stats(),
            "decks": list(self.data.get("decks", {}).values()),
            "collection_sample": list(self.data.get("collection", {}).values())[:10],
            "tournaments": self.tournaments,
        }