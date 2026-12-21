# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from card_tcg_ia.core.models import Card

YGOPRODECK_API_BASE_URL = "https://db.ygoprodeck.com/api/v7"


class YGOProDeckClient:
    """Cliente de consulta a YGOProDeck API v7 para cartas y sets de Yu-Gi-Oh! con caché local."""

    def __init__(
        self,
        cache_dir: str | Path = ".cache/duel_monsters",
        ttl_seconds: int = 86400,
        timeout: int = 20,
        base_url: str = YGOPRODECK_API_BASE_URL,
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self.api_cache_dir = self.cache_dir / "ygoprodeck"
        self.sync_meta_file = self.cache_dir / "ygoprodeck_sync.json"
        self.api_cache_dir.mkdir(parents=True, exist_ok=True)
        self.ttl_seconds = ttl_seconds
        self.timeout = timeout
        self.base_url = base_url.rstrip("/")

    def _headers(self) -> dict[str, str]:
        return {
            "User-Agent": "CardTCGIA/0.1",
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

    def search_cards(
        self,
        name: str | None = None,
        card_type: str | None = None,
        level: int | None = None,
        force_refresh: bool = False,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {}
        if name:
            params["fname"] = name.strip()
        if card_type:
            params["type"] = card_type.strip()
        if level is not None:
            params["level"] = int(level)
        payload = self._get_json("cardinfo.php", params=params, force_refresh=force_refresh)
        if isinstance(payload, dict) and isinstance(payload.get("data"), list):
            return [row for row in payload["data"] if isinstance(row, dict)]
        return []

    def list_sets(self, force_refresh: bool = False) -> list[dict[str, Any]]:
        """Obtiene el catálogo de sets/expansiones desde YGOProDeck (/cardsets.php)."""
        payload = self._get_json("cardsets.php", force_refresh=force_refresh)
        if isinstance(payload, list):
            return [row for row in payload if isinstance(row, dict)]
        if isinstance(payload, dict) and isinstance(payload.get("data"), list):
            return [row for row in payload["data"] if isinstance(row, dict)]
        return []

    def sync_latest(
        self,
        name: str | None = None,
        card_type: str | None = None,
        force_refresh: bool = True,
    ) -> dict[str, Any]:
        """Sincroniza expansiones y cartas en caché local y devuelve el resumen."""
        sets = self.list_sets(force_refresh=force_refresh)
        cards = self.search_cards(name=name, card_type=card_type, force_refresh=force_refresh)
        latest_set = sets[-1] if sets else {}
        summary = {
            "sets_count": len(sets),
            "latest_set_name": str(latest_set.get("set_name", "")),
            "latest_set_code": str(latest_set.get("set_code", "")),
            "cards_synced": len(cards),
            "synced_at": time.time(),
        }
        self.sync_meta_file.write_text(json.dumps(summary, ensure_ascii=False), encoding="utf-8")
        return summary

    @staticmethod
    def normalize_api_card(raw: dict[str, Any]) -> Card:
        card_id = str(raw.get("id", "ygo-unknown"))
        name = str(raw.get("name", "Carta Desconocida"))
        raw_type = str(raw.get("type", "Normal Monster")).lower()

        if "spell" in raw_type:
            mapped_type = "spell"
            subtype = raw_type.replace("spell card", "").strip() or "normal"
        elif "trap" in raw_type:
            mapped_type = "trap"
            subtype = raw_type.replace("trap card", "").strip() or "normal"
        elif "token" in raw_type:
            mapped_type = "token"
            subtype = "token"
        else:
            mapped_type = "monster"
            subtype = raw_type

        return Card(
            card_id=card_id,
            name=name,
            card_type=mapped_type,
            card_subtype=subtype,
            atk=int(raw.get("atk") or 0),
            defense=int(raw.get("def") or 0),
            level=int(raw.get("level") or 0),
            link_rating=int(raw.get("linkval") or 0),
            metadata={
                "attribute": raw.get("attribute"),
                "race": raw.get("race"),
                "desc": raw.get("desc", ""),
                "scale": raw.get("scale"),
                "link_markers": list(raw.get("linkmarkers") or []),
            },
        )