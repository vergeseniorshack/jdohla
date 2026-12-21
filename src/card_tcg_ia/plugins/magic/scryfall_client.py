# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

SCRYFALL_API_BASE_URL = "https://api.scryfall.com"


class ScryfallCatalogClient:
    """Cliente de consulta a la API de Scryfall para cartas y expansiones de Magic con caché local."""

    def __init__(
        self,
        cache_dir: str | Path = ".cache/magic",
        ttl_seconds: int = 86400,
        timeout: int = 20,
        base_url: str = SCRYFALL_API_BASE_URL,
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self.api_cache_dir = self.cache_dir / "scryfall"
        self.sync_meta_file = self.cache_dir / "scryfall_sync.json"
        self.api_cache_dir.mkdir(parents=True, exist_ok=True)
        self.ttl_seconds = ttl_seconds
        self.timeout = timeout
        self.base_url = base_url.rstrip("/")

    def _headers(self) -> dict[str, str]:
        return {
            "User-Agent": "CardTCGIA/0.1 (https://github.com/card-tcg-ia)",
            "Accept": "application/json",
        }

    def _cache_path(self, url: str) -> Path:
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
        return self.api_cache_dir / f"{digest}.json"

    def _get_json(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        force_refresh: bool = False,
    ) -> Any:
        clean_params = {k: v for k, v in (params or {}).items() if v is not None and v != ""}
        query = f"?{urlencode(clean_params)}" if clean_params else ""
        url = f"{self.base_url}/{path.lstrip('/')}{query}"
        cache_file = self._cache_path(url)

        if not force_refresh and cache_file.exists():
            if (time.time() - cache_file.stat().st_mtime) <= self.ttl_seconds:
                return json.loads(cache_file.read_text(encoding="utf-8"))

        req = Request(url, headers=self._headers())
        with urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read().decode("utf-8")

        parsed = json.loads(raw)
        cache_file.write_text(json.dumps(parsed, ensure_ascii=False), encoding="utf-8")
        return parsed

    def get_card_named(self, exact_name: str, force_refresh: bool = False) -> dict[str, Any]:
        """Consulta una carta por nombre exacto en Scryfall (/cards/named?exact=...)."""
        return self._get_json("cards/named", params={"exact": exact_name}, force_refresh=force_refresh)

    def search_cards(self, query: str, page: int = 1, force_refresh: bool = False) -> list[dict[str, Any]]:
        """Busca cartas usando la sintaxis de búsqueda de Scryfall (/cards/search?q=...)."""
        payload = self._get_json(
            "cards/search",
            params={"q": query, "page": max(1, page)},
            force_refresh=force_refresh,
        )
        if isinstance(payload, dict) and isinstance(payload.get("data"), list):
            return [c for c in payload["data"] if isinstance(c, dict)]
        return []

    def get_card_by_id(self, scryfall_id: str, force_refresh: bool = False) -> dict[str, Any]:
        """Obtiene una carta por su ID de Scryfall (/cards/<id>)."""
        safe_id = quote(scryfall_id.strip(), safe="")
        return self._get_json(f"cards/{safe_id}", force_refresh=force_refresh)

    def list_sets(self, force_refresh: bool = False) -> list[dict[str, Any]]:
        """Lista expansiones (sets) de Magic desde Scryfall (/sets)."""
        payload = self._get_json("sets", force_refresh=force_refresh)
        if isinstance(payload, dict) and isinstance(payload.get("data"), list):
            return [s for s in payload["data"] if isinstance(s, dict)]
        return []

    def sync_latest(
        self,
        query: str = "game:paper",
        max_pages: int = 1,
        force_refresh: bool = True,
    ) -> dict[str, Any]:
        """Sincroniza últimas expansiones y cartas recientes en caché local."""
        sets = self.list_sets(force_refresh=force_refresh)
        latest_set = sets[0] if sets else {}
        synced_cards: list[dict[str, Any]] = []
        pages = max(1, int(max_pages))

        for page in range(1, pages + 1):
            batch = self.search_cards(query=query, page=page, force_refresh=force_refresh)
            if not batch:
                break
            synced_cards.extend(batch)

        summary = {
            "sets_count": len(sets),
            "latest_set_code": str(latest_set.get("code", "")),
            "latest_set_name": str(latest_set.get("name", "")),
            "cards_synced": len(synced_cards),
            "query": query,
            "synced_at": time.time(),
        }
        self.sync_meta_file.write_text(json.dumps(summary, ensure_ascii=False), encoding="utf-8")
        return summary