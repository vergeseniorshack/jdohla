# free signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from card_tcg_ia.core.models import Card


SCRYFALL_API_BASE = "https://api.scryfall.com"
DEFAULT_CACHE_DIR = Path(".cache/magic")

_SUPPORTED_KEYWORDS: tuple[str, ...] = (
    "flying",
    "first strike",
    "double strike",
    "trample",
    "haste",
    "deathtouch",
    "lifelink",
    "vigilance",
    "reach",
)


@dataclass
class MagicCatalogClient:
    """Cliente de cartas individuales y expansiones de Magic con cache en .cache/magic/."""

    cache_dir: Path = field(default_factory=lambda: DEFAULT_CACHE_DIR)
    timeout_seconds: int = 15
    user_agent: str = "CardTCGIA/0.9 (+https://github.com/RootDouglas10/card-tcg-ia)"

    def __post_init__(self) -> None:
        self.cache_dir = Path(self.cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        (self.cache_dir / "cards").mkdir(parents=True, exist_ok=True)
        (self.cache_dir / "sets").mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _slug(value: str) -> str:
        clean = re.sub(r"[^a-zA-Z0-9_-]+", "_", value.strip().lower())
        return clean.strip("_") or "item"

    def _read_json(self, path: Path) -> Any | None:
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def _write_json(self, path: Path, payload: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def _fetch_json(self, url: str, cache_path: Path, force_refresh: bool = False) -> Any:
        if not force_refresh:
            cached = self._read_json(cache_path)
            if cached is not None:
                return cached

        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": self.user_agent,
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
                raw = resp.read().decode("utf-8")
                data = json.loads(raw)
                self._write_json(cache_path, data)
                return data
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            fallback = self._read_json(cache_path)
            if fallback is not None:
                return fallback
            raise RuntimeError(f"No se pudo consultar el catalogo de Magic ({url}): {exc}") from exc

    def get_card_by_name(self, name: str, force_refresh: bool = False) -> dict[str, Any]:
        """Busca una carta individual por nombre exacto/aproximado y la cachea."""
        query = urllib.parse.urlencode({"fuzzy": name.strip()})
        url = f"{SCRYFALL_API_BASE}/cards/named?{query}"
        cache_path = self.cache_dir / "cards" / f"name_{self._slug(name)}.json"
        return self._fetch_json(url, cache_path, force_refresh=force_refresh)

    def get_card_by_id(self, card_id: str, force_refresh: bool = False) -> dict[str, Any]:
        """Busca una carta individual por su ID en la API y la cachea."""
        clean_id = urllib.parse.quote(card_id.strip())
        url = f"{SCRYFALL_API_BASE}/cards/{clean_id}"
        cache_path = self.cache_dir / "cards" / f"id_{self._slug(card_id)}.json"
        return self._fetch_json(url, cache_path, force_refresh=force_refresh)

    def search_cards(self, query: str, force_refresh: bool = False) -> list[dict[str, Any]]:
        """Busca cartas por criterio (nombre, color, tipo, expansion, etc.)."""
        q = urllib.parse.urlencode({"q": query.strip()})
        url = f"{SCRYFALL_API_BASE}/cards/search?{q}"
        cache_path = self.cache_dir / "cards" / f"search_{self._slug(query)}.json"
        data = self._fetch_json(url, cache_path, force_refresh=force_refresh)
        if isinstance(data, dict) and isinstance(data.get("data"), list):
            return data["data"]
        if isinstance(data, list):
            return data
        return []

    def list_sets(self, force_refresh: bool = False) -> list[dict[str, Any]]:
        """Lista las expansiones/sets disponibles y los guarda en cache."""
        url = f"{SCRYFALL_API_BASE}/sets"
        cache_path = self.cache_dir / "sets" / "all_sets.json"
        data = self._fetch_json(url, cache_path, force_refresh=force_refresh)
        if isinstance(data, dict) and isinstance(data.get("data"), list):
            return data["data"]
        if isinstance(data, list):
            return data
        return []

    def get_set_info(self, set_code: str, force_refresh: bool = False) -> dict[str, Any]:
        """Consulta los metadatos de una expansion individual por su codigo (ej. 'mh3', 'dsk')."""
        code = urllib.parse.quote(set_code.strip().lower())
        url = f"{SCRYFALL_API_BASE}/sets/{code}"
        cache_path = self.cache_dir / "sets" / f"set_{self._slug(set_code)}.json"
        return self._fetch_json(url, cache_path, force_refresh=force_refresh)

    def get_set_cards(self, set_code: str, force_refresh: bool = False) -> list[dict[str, Any]]:
            """Obtiene las cartas pertenecientes a una expansion concreta y las cachea."""
            code = set_code.strip().lower()
            query = urllib.parse.urlencode({"q": f"set:{code}"})
            url = f"{SCRYFALL_API_BASE}/cards/search?{query}"
            cache_path = self.cache_dir / "sets" / f"cards_{self._slug(code)}.json"

            if not force_refresh:
                cached = self._read_json(cache_path)
                if isinstance(cached, dict) and isinstance(cached.get("data"), list):
                    return cached["data"]
                if isinstance(cached, list):
                    return cached

            all_cards: list[dict[str, Any]] = []
            next_url: str | None = url
            visited: set[str] = set()

            try:
                while next_url and next_url not in visited:
                    visited.add(next_url)
                    req = urllib.request.Request(
                        next_url,
                        headers={
                            "User-Agent": self.user_agent,
                            "Accept": "application/json",
                        },
                    )
                    with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
                        page = json.loads(resp.read().decode("utf-8"))
                    if isinstance(page, dict) and isinstance(page.get("data"), list):
                        all_cards.extend(page["data"])
                        next_url = page.get("next_page") if page.get("has_more") else None
                    elif isinstance(page, list):
                        all_cards.extend(page)
                        next_url = None
                    else:
                        next_url = None

                self._write_json(cache_path, {"data": all_cards})
                return all_cards
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                fallback = self._read_json(cache_path)
                if isinstance(fallback, dict) and isinstance(fallback.get("data"), list):
                    return fallback["data"]
                if isinstance(fallback, list):
                    return fallback
                raise RuntimeError(f"No se pudo consultar el catalogo de Magic ({url}): {exc}") from exc

    @staticmethod
    def _parse_int(value: Any, default: int = 0) -> int:
            if value is None:
                return default
            try:
                return int(float(str(value).strip()))
            except ValueError:
                return default

    @staticmethod
    def _infer_card_type(type_line: str) -> str:
        low = type_line.lower()
        for main_type in (
            "creature",
            "planeswalker",
            "land",
            "instant",
            "sorcery",
            "artifact",
            "enchantment",
            "battle",
        ):
            if main_type in low:
                return main_type
        return "spell"

    def scryfall_to_card(
        self, raw_card: dict[str, Any], index: int = 0, idx: int | None = None
    ) -> Card:
        """Convierte un diccionario de carta de Scryfall al modelo Card del motor."""
        pos = idx if idx is not None else index
        name = str(raw_card.get("name") or f"Magic Card {pos + 1}")
        type_line = str(raw_card.get("type_line") or "")
        card_type = self._infer_card_type(type_line)

        front_part = type_line.split("//")[0].strip()
        subtype_part = front_part.split("—", maxsplit=1)[1].strip() if "—" in front_part else "normal"
        card_subtype = subtype_part.split()[0].lower() if subtype_part else "normal"

        atk = self._parse_int(raw_card.get("power"), 0)
        toughness = self._parse_int(raw_card.get("toughness"), 0)
        cmc = self._parse_int(raw_card.get("cmc"), 0)

        oracle_text = str(raw_card.get("oracle_text") or "")
        raw_kw = raw_card.get("keywords") or []
        keywords = [str(k).strip().lower() for k in raw_kw if str(k).strip().lower() in _SUPPORTED_KEYWORDS]
        if not keywords and oracle_text:
            low_oracle = oracle_text.lower()
            for kw in _SUPPORTED_KEYWORDS:
                if re.search(rf"\b{re.escape(kw)}\b", low_oracle):
                    keywords.append(kw)

        cid = str(raw_card.get("id") or f"mtg_{self._slug(name)}_{pos}")
        return Card(
            card_id=cid,
            name=name,
            card_type=card_type,
            card_subtype=card_subtype,
            atk=atk,
            defense=toughness,
            level=cmc,
            metadata={
                "mana_cost": raw_card.get("mana_cost", ""),
                "cmc": cmc,
                "type_line": type_line,
                "toughness": toughness,
                "color_identity": list(raw_card.get("color_identity") or []),
                "set": raw_card.get("set", ""),
                "keywords": keywords,
                "haste": "haste" in keywords,
                "vigilance": "vigilance" in keywords,
                "tapped": False,
            },
        )

    def sync_cards_by_name(
        self, names: list[str], force_refresh: bool = False
    ) -> list[dict[str, Any]]:
        """Sincroniza una lista de nombres de cartas hacia la cache local."""
        synced: list[dict[str, Any]] = []
        for name in names:
            clean = name.strip()
            if not clean:
                continue
            synced.append(self.get_card_by_name(clean, force_refresh=force_refresh))
        return synced

    def sync_set_to_cards(
        self, set_code: str, force_refresh: bool = False
    ) -> list[Card]:
        """Descarga/lee una expansion de Scryfall y devuelve sus cartas como objetos Card."""
        raw_cards = self.get_set_cards(set_code=set_code, force_refresh=force_refresh)
        return [self.scryfall_to_card(item, idx=i) for i, item in enumerate(raw_cards)]