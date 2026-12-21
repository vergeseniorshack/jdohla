# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
﻿import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from pydantic import BaseModel, Field

from card_tcg_ia.core.models import Card

POKEMON_TCG_API_BASE_URL = "https://api.pokemontcg.io/v2"
STANDARD_2026_LEGAL_MARKS = {"H", "I", "J", "K"}
BASIC_ENERGY_NAMES = {
    "grass energy",
    "fire energy",
    "water energy",
    "lightning energy",
    "psychic energy",
    "fighting energy",
    "darkness energy",
    "metal energy",
    "basic grass energy",
    "basic fire energy",
    "basic water energy",
    "basic lightning energy",
    "basic psychic energy",
    "basic fighting energy",
    "basic darkness energy",
    "basic metal energy",
}


class DeckValidationResult(BaseModel):
    """Resultado estructurado de validación de un mazo de Pokémon TCG."""

    valid: bool
    format_name: str
    total_cards: int
    basic_pokemon_count: int
    errors: list[str] = Field(default_factory=list)


def _parse_damage_int(raw_damage: Any) -> int:
    if raw_damage is None:
        return 0
    digits = re.findall(r"\d+", str(raw_damage))
    return int(digits[0]) if digits else 0


class PokemonCatalogClient:
    """Cliente y buscador de cartas/expansiones de Pokémon TCG con caché local, imágenes y validador."""

    def __init__(
        self,
        cache_dir: str | Path = ".cache/pokemon",
        ttl_seconds: int = 86400,
        timeout: int = 20,
        base_url: str = POKEMON_TCG_API_BASE_URL,
        api_key: str | None = None,
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self.api_cache_dir = self.cache_dir / "api"
        self.images_dir = self.cache_dir / "images"
        self.version_file = self.cache_dir / "db_version.json"
        self.api_cache_dir.mkdir(parents=True, exist_ok=True)
        self.images_dir.mkdir(parents=True, exist_ok=True)
        self.ttl_seconds = ttl_seconds
        self.timeout = timeout
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key

    def _cache_path_for_url(self, url: str) -> Path:
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
        return self.api_cache_dir / f"{digest}.json"

    def _headers(self) -> dict[str, str]:
        headers = {"User-Agent": "CardTCGIA/1.0", "Accept": "application/json"}
        if self.api_key:
            headers["X-Api-Key"] = self.api_key
        return headers

    def _fetch_json(
        self,
        endpoint: str,
        params: dict[str, Any] | None = None,
        force_refresh: bool = False,
        bypass_cache: bool = False,
    ) -> Any:
        clean_params = {k: v for k, v in (params or {}).items() if v is not None and v != ""}
        query_str = f"?{urlencode(clean_params)}" if clean_params else ""
        url = f"{self.base_url}/{endpoint.lstrip('/')}{query_str}"
        cache_file = self._cache_path_for_url(url)

        if not force_refresh and not bypass_cache and cache_file.exists():
            age = time.time() - cache_file.stat().st_mtime
            if age <= self.ttl_seconds:
                return json.loads(cache_file.read_text(encoding="utf-8"))

        req = Request(url, headers=self._headers())
        with urlopen(req, timeout=self.timeout) as resp:
            raw_text = resp.read().decode("utf-8")

        parsed = json.loads(raw_text)
        if not bypass_cache:
            cache_file.write_text(json.dumps(parsed, ensure_ascii=False), encoding="utf-8")
        return parsed

    def clear_api_cache(self) -> int:
        """Elimina archivos cacheados de respuestas JSON para forzar lectura fresca."""
        removed = 0
        for item in self.api_cache_dir.glob("*.json"):
            item.unlink(missing_ok=True)
            removed += 1
        return removed

    def check_db_version(self) -> dict[str, Any]:
        """Consulta el último set publicado en /sets para construir huella de versión del catálogo."""
        payload = self._fetch_json(
            "sets",
            params={"orderBy": "-releaseDate", "pageSize": 1, "page": 1},
            bypass_cache=True,
        )
        sets_data = payload.get("data", []) if isinstance(payload, dict) else []
        latest_set = sets_data[0] if sets_data and isinstance(sets_data[0], dict) else {}
        total_sets = int(payload.get("totalCount", len(sets_data))) if isinstance(payload, dict) else 0
        latest_id = str(latest_set.get("id", "unknown"))
        updated_at = str(latest_set.get("updatedAt") or latest_set.get("releaseDate") or "")

        version_info = {
            "database_version": f"{total_sets}:{latest_id}",
            "latest_set_id": latest_id,
            "latest_set_name": str(latest_set.get("name", "")),
            "last_update": updated_at,
            "checked_at": time.time(),
        }
        self.version_file.write_text(json.dumps(version_info, ensure_ascii=False), encoding="utf-8")
        return version_info

    def sync_if_updated(self) -> dict[str, Any]:
        """Comprueba si cambió el catálogo de sets y limpia la caché si hay nuevas expansiones."""
        previous_version = ""
        if self.version_file.exists():
            try:
                saved = json.loads(self.version_file.read_text(encoding="utf-8"))
                previous_version = str(saved.get("database_version", ""))
            except Exception:
                previous_version = ""

        current_info = self.check_db_version()
        current_version = current_info.get("database_version", "")
        updated = bool(current_version and previous_version and current_version != previous_version)
        cleared_files = self.clear_api_cache() if updated else 0
        return {
            "updated": updated,
            "previous_version": previous_version,
            "current_version": current_version,
            "last_update": current_info.get("last_update", ""),
            "cleared_cache_files": cleared_files,
        }

    def sync_latest(
        self,
        standard_only: bool = False,
        page_size: int = 25,
        force_refresh: bool = True,
    ) -> dict[str, Any]:
        """Sincroniza expansiones recientes y una página inicial de cartas en caché local."""
        sync_status = self.sync_if_updated()
        sets = self.list_sets(standard_only=standard_only, force_refresh=force_refresh)
        cards = self.search_cards(
            format_legality="standard" if standard_only else None,
            page=1,
            page_size=page_size,
            force_refresh=force_refresh,
        )
        latest_set = sets[0] if sets else {}
        return {
            **sync_status,
            "sets_count": len(sets),
            "latest_set_id": str(latest_set.get("set_id", "")),
            "latest_set_name": str(latest_set.get("name", "")),
            "cards_synced": len(cards),
        }

    def list_sets(self, standard_only: bool = False, force_refresh: bool = False) -> list[dict[str, Any]]:
        """Devuelve expansiones (sets) normalizadas con serie, total de cartas y legalidades."""
        params: dict[str, Any] = {"orderBy": "-releaseDate"}
        if standard_only:
            params["q"] = "legalities.standard:legal"
        payload = self._fetch_json("sets", params=params, force_refresh=force_refresh)
        raw_sets = payload.get("data", []) if isinstance(payload, dict) else []
        return [
            {
                "set_id": str(s.get("id", "")),
                "name": str(s.get("name", "")),
                "series": str(s.get("series", "")),
                "printed_total": int(s.get("printedTotal", 0) or 0),
                "total": int(s.get("total", 0) or 0),
                "release_date": str(s.get("releaseDate", "")),
                "ptcgo_code": str(s.get("ptcgoCode", "")),
                "legalities": dict(s.get("legalities") or {}),
                "images": dict(s.get("images") or {}),
            }
            for s in raw_sets
            if isinstance(s, dict)
        ]

    def build_search_query(
        self,
        name: str | None = None,
        supertype: str | None = None,
        subtype: str | None = None,
        pokemon_type: str | None = None,
        set_id: str | None = None,
        regulation_mark: str | None = None,
        format_legality: str | None = None,
    ) -> str:
        """Construye la cadena Lucene `q` oficial de Pokémon TCG API v2."""
        clauses: list[str] = []
        if name:
            safe_name = name.strip().replace('"', "")
            clauses.append(f'name:"*{safe_name}*"' if " " in safe_name else f"name:*{safe_name}*")
        if supertype:
            clauses.append(f'supertype:"{supertype.strip()}"')
        if subtype:
            clauses.append(f'subtypes:"{subtype.strip()}"')
        if pokemon_type:
            clauses.append(f'types:"{pokemon_type.strip()}"')
        if set_id:
            clauses.append(f"set.id:{set_id.strip()}")
        if regulation_mark:
            clauses.append(f"regulationMark:{regulation_mark.strip().upper()}")
        if format_legality:
            fmt = format_legality.strip().lower()
            if fmt in ("standard", "expanded", "unlimited"):
                clauses.append(f"legalities.{fmt}:legal")
        return " ".join(clauses)

    def search_cards(
        self,
        name: str | None = None,
        supertype: str | None = None,
        subtype: str | None = None,
        pokemon_type: str | None = None,
        set_id: str | None = None,
        regulation_mark: str | None = None,
        format_legality: str | None = None,
        page: int = 1,
        page_size: int = 25,
        force_refresh: bool = False,
    ) -> list[Card]:
        """Busca cartas en Pokémon TCG API v2 y las devuelve normalizadas al modelo Card."""
        q = self.build_search_query(
            name=name,
            supertype=supertype,
            subtype=subtype,
            pokemon_type=pokemon_type,
            set_id=set_id,
            regulation_mark=regulation_mark,
            format_legality=format_legality,
        )
        params: dict[str, Any] = {"page": max(1, page), "pageSize": max(1, min(250, page_size))}
        if q:
            params["q"] = q
        payload = self._fetch_json("cards", params=params, force_refresh=force_refresh)
        raw_cards = payload.get("data", []) if isinstance(payload, dict) else []
        return [self.normalize_api_card(raw) for raw in raw_cards if isinstance(raw, dict)]

    def download_card_image(self, card: Card, size: str = "small") -> Path | None:
        """Descarga y guarda localmente la imagen ('small' o 'large') de una carta normalizada."""
        images = card.metadata.get("images") or {}
        img_url = images.get(size) or images.get("small") or images.get("large")
        if not img_url:
            return None
        safe_id = re.sub(r"[^a-zA-Z0-9_-]", "_", card.card_id)
        dest = self.images_dir / f"{safe_id}_{size}.png"
        if dest.exists():
            return dest
        req = Request(str(img_url), headers={"User-Agent": "CardTCGIA/1.0"})
        with urlopen(req, timeout=self.timeout) as resp:
            dest.write_bytes(resp.read())
        return dest

    @staticmethod
    def normalize_api_card(raw: dict[str, Any]) -> Card:
        """Convierte un registro crudo de Pokémon TCG API v2 en una instancia Card del motor."""
        card_id = str(raw.get("id", "pkmn-unknown"))
        name = str(raw.get("name", "Carta Desconocida"))
        raw_supertype = str(raw.get("supertype", "Pokémon")).strip().lower()
        subtypes = [str(s) for s in (raw.get("subtypes") or [])]
        subtypes_lower = {s.lower() for s in subtypes}

        set_info = raw.get("set") if isinstance(raw.get("set"), dict) else {}
        legalities = {
            str(k).lower(): str(v).lower()
            for k, v in (raw.get("legalities") or {}).items()
            if v is not None
        }
        reg_mark = str(raw.get("regulationMark") or "").strip().upper() or None
        images = dict(raw.get("images") or {})
        rarity = str(raw.get("rarity") or "")

        # Detección de Rule Box y valor de premios
        rule_box: str | None = None
        prize_value = 1
        if "vmax" in subtypes_lower or "tag team" in subtypes_lower:
            rule_box = "vmax" if "vmax" in subtypes_lower else "tag_team"
            prize_value = 3
        elif "ex" in subtypes_lower or "mega" in subtypes_lower:
            rule_box = "mega_ex" if "mega" in subtypes_lower else "ex"
            prize_value = 2
        elif "v" in subtypes_lower or "vstar" in subtypes_lower or "gx" in subtypes_lower:
            rule_box = "vstar" if "vstar" in subtypes_lower else "v"
            prize_value = 2
        elif "radiant" in subtypes_lower:
            rule_box = "radiant"
            prize_value = 1
        elif "ace spec" in subtypes_lower:
            rule_box = "ace_spec"

        common_meta: dict[str, Any] = {
            "subtypes": subtypes,
            "regulation_mark": reg_mark,
            "legalities": legalities,
            "set_id": str(set_info.get("id", "")),
            "set_name": str(set_info.get("name", "")),
            "set_series": str(set_info.get("series", "")),
            "number": str(raw.get("number", "")),
            "rarity": rarity,
            "images": images,
            "rules_text": list(raw.get("rules") or []),
            "rule_box": rule_box,
        }

        # 1. Energía
        if "energy" in raw_supertype:
            is_basic = "basic" in subtypes_lower or name.strip().lower() in BASIC_ENERGY_NAMES
            types_list = [str(t).lower() for t in (raw.get("types") or [])]
            inferred_type = types_list[0] if types_list else "colorless"
            if inferred_type == "colorless":
                for candidate in ("grass", "fire", "water", "lightning", "psychic", "fighting", "darkness", "metal"):
                    if candidate in name.lower():
                        inferred_type = candidate
                        break
            meta = {
                **common_meta,
                "energy_type": inferred_type,
                "is_basic_energy": is_basic,
            }
            return Card(
                card_id=card_id,
                name=name,
                card_type="energy",
                card_subtype="basic" if is_basic else "special",
                metadata=meta,
            )

        # 2. Entrenador
        if "trainer" in raw_supertype:
            if "supporter" in subtypes_lower:
                tr_subtype = "supporter"
            elif "stadium" in subtypes_lower:
                tr_subtype = "stadium"
            elif "pokémon tool" in subtypes_lower or "tool" in subtypes_lower:
                tr_subtype = "tool"
            else:
                tr_subtype = "item"
            meta = {
                **common_meta,
                "effect": "none",
                "amount": 0,
            }
            return Card(
                card_id=card_id,
                name=name,
                card_type="trainer",
                card_subtype=tr_subtype,
                metadata=meta,
            )

        # 3. Pokémon
        if "stage 2" in subtypes_lower:
            stage = "stage_2"
        elif "stage 1" in subtypes_lower:
            stage = "stage_1"
        else:
            stage = "basic"

        raw_types = [str(t).lower() for t in (raw.get("types") or ["colorless"])]
        primary_type = raw_types[0] if raw_types else "colorless"
        hp = _parse_damage_int(raw.get("hp")) or 60

        attacks: list[dict[str, Any]] = []
        for atk in raw.get("attacks") or []:
            if not isinstance(atk, dict):
                continue
            attacks.append(
                {
                    "name": str(atk.get("name", "Ataque")),
                    "cost": [str(c).lower() for c in (atk.get("cost") or [])],
                    "damage": _parse_damage_int(atk.get("damage")),
                    "raw_damage": str(atk.get("damage", "")),
                    "text": str(atk.get("text", "")),
                }
            )

        abilities: list[dict[str, Any]] = []
        for ab in raw.get("abilities") or []:
            if not isinstance(ab, dict):
                continue
            abilities.append(
                {
                    "name": str(ab.get("name", "Habilidad")),
                    "type": str(ab.get("type", "Ability")),
                    "text": str(ab.get("text", "")),
                    "effect": "none",
                }
            )

        weaknesses = raw.get("weaknesses") or []
        weakness_type = (
            str(weaknesses[0].get("type", "")).lower()
            if weaknesses and isinstance(weaknesses[0], dict) and weaknesses[0].get("type")
            else None
        )
        resistances = raw.get("resistances") or []
        resistance_type = (
            str(resistances[0].get("type", "")).lower()
            if resistances and isinstance(resistances[0], dict) and resistances[0].get("type")
            else None
        )
        retreat_cost = int(raw.get("convertedRetreatCost") or len(raw.get("retreatCost") or []))

        meta = {
            **common_meta,
            "hp": hp,
            "damage": 0,
            "pokemon_type": primary_type,
            "all_types": raw_types,
            "evolves_from": raw.get("evolvesFrom"),
            "attacks": attacks,
            "abilities": abilities,
            "weakness": weakness_type,
            "resistance": resistance_type,
            "retreat_cost": max(0, retreat_cost),
            "prize_value": prize_value,
            "attached_energies": [],
            "attached_tool": None,
            "special_conditions": [],
            "played_turn": None,
            "ability_used_turn": 0,
        }
        return Card(
            card_id=card_id,
            name=name,
            card_type="pokemon",
            card_subtype=stage,
            metadata=meta,
        )


def is_card_legal_in_format(
    card: Card,
    format_name: str = "standard",
    legal_standard_marks: set[str] = STANDARD_2026_LEGAL_MARKS,
) -> bool:
    """Evalúa si una carta es legal en standard (2026-27 H+), expanded, unlimited o glc."""
    fmt = format_name.strip().lower()
    is_basic_energy = (
        card.card_type == "energy"
        and (card.card_subtype == "basic" or bool(card.metadata.get("is_basic_energy")))
    )
    if is_basic_energy:
        return True

    legalities: dict[str, str] = {
        str(k).lower(): str(v).lower()
        for k, v in (card.metadata.get("legalities") or {}).items()
    }
    reg_mark = str(card.metadata.get("regulation_mark") or "").strip().upper()

    if fmt == "unlimited":
        return legalities.get("unlimited", "legal") != "banned"

    if fmt == "expanded":
        if legalities:
            return legalities.get("expanded") == "legal"
        return True

    if fmt == "standard":
        if legalities.get("standard") == "banned":
            return False
        if reg_mark:
            return reg_mark in legal_standard_marks
        if "standard" in legalities:
            return legalities["standard"] == "legal"
        return True

    if fmt == "glc":
        if card.metadata.get("rule_box") is not None:
            return False
        if legalities and legalities.get("expanded") == "banned":
            return False
        return True

    return False


def validate_pokemon_deck(
    cards: list[Card],
    format_name: str = "standard",
    expected_size: int = 60,
) -> DeckValidationResult:
    """Valida reglas oficiales de construcción de mazos de Pokémon TCG."""
    fmt = format_name.strip().lower()
    errors: list[str] = []
    total = len(cards)

    if total != expected_size:
        errors.append(f"El mazo tiene {total} cartas; se requieren exactamente {expected_size}.")

    basic_pokemon_count = sum(
        1 for c in cards if c.card_type == "pokemon" and c.card_subtype == "basic"
    )
    if basic_pokemon_count < 1:
        errors.append("El mazo debe incluir al menos 1 Pokémon Básico.")

    max_copies = 1 if fmt == "glc" else 4
    name_counts: dict[str, int] = {}
    ace_spec_count = 0
    radiant_count = 0
    pokemon_types_seen: set[str] = set()

    for card in cards:
        is_basic_energy = (
            card.card_type == "energy"
            and (card.card_subtype == "basic" or bool(card.metadata.get("is_basic_energy")))
        )
        if not is_basic_energy:
            key = card.name.strip()
            name_counts[key] = name_counts.get(key, 0) + 1

        rule_box = str(card.metadata.get("rule_box") or "").lower()
        subtypes_lower = {str(s).lower() for s in (card.metadata.get("subtypes") or [])}
        if rule_box == "ace_spec" or "ace spec" in subtypes_lower:
            ace_spec_count += 1
        if rule_box == "radiant" or "radiant" in subtypes_lower:
            radiant_count += 1

        if card.card_type == "pokemon":
            ptype = str(card.metadata.get("pokemon_type") or "").lower()
            if ptype:
                pokemon_types_seen.add(ptype)

        if not is_card_legal_in_format(card, format_name=fmt):
            errors.append(f"Carta no legal en formato '{fmt}': {card.name} ({card.card_id}).")

    for cname, count in name_counts.items():
        if count > max_copies:
            errors.append(f"Exceso de copias para '{cname}': {count} (máximo {max_copies}).")

    if ace_spec_count > 1:
        errors.append(f"El mazo contiene {ace_spec_count} cartas ACE SPEC (máximo 1 permitida).")

    if radiant_count > 1:
        errors.append(f"El mazo contiene {radiant_count} Pokémon Radiantes (máximo 1 permitido).")

    if fmt == "glc" and len(pokemon_types_seen) > 1:
        errors.append(f"Formato GLC exige un solo tipo de Pokémon; encontrados: {sorted(pokemon_types_seen)}.")

    return DeckValidationResult(
        valid=len(errors) == 0,
        format_name=fmt,
        total_cards=total,
        basic_pokemon_count=basic_pokemon_count,
        errors=errors,
    )
