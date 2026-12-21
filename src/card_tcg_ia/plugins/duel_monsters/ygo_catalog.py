import hashlib
import json
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from card_tcg_ia.core.models import Card

YGOPRODECK_BASE_URL = "https://db.ygoprodeck.com/api/v7"


class YGOCatalogClient:
    """Cliente y buscador de cartas/expansiones de Yu-Gi-Oh! con caché local e imágenes."""

    def __init__(
        self,
        cache_dir: str | Path = ".cache/ygo",
        ttl_seconds: int = 86400,
        timeout: int = 20,
        base_url: str = YGOPRODECK_BASE_URL,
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

    def _cache_path_for_url(self, url: str) -> Path:
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
        return self.api_cache_dir / f"{digest}.json"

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

        req = Request(url, headers={"User-Agent": "CardTCGIA/1.0"})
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
        """Consulta checkDBVer.php y guarda la última versión conocida en disco."""
        data = self._fetch_json("checkDBVer.php", bypass_cache=True)
        entry = data[0] if isinstance(data, list) and data and isinstance(data[0], dict) else {}
        version_info = {
            "database_version": str(entry.get("database_version", "")),
            "last_update": str(entry.get("last_update", "")),
            "checked_at": time.time(),
        }
        self.version_file.write_text(json.dumps(version_info, ensure_ascii=False), encoding="utf-8")
        return version_info

    def sync_if_updated(self) -> dict[str, Any]:
        """Comprueba si cambió la versión de la base de datos y limpia la caché si hubo cambios."""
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

    def list_sets(self, force_refresh: bool = False) -> list[dict[str, Any]]:
        """Devuelve todas las expansiones, mazos y ediciones disponibles."""
        data = self._fetch_json("cardsets.php", force_refresh=force_refresh)
        return data if isinstance(data, list) else []

    def search_cards(
        self,
        name: str | None = None,
        fname: str | None = None,
        cardset: str | None = None,
        card_type: str | None = None,
        attribute: str | None = None,
        race: str | None = None,
        level: int | None = None,
        scale: int | None = None,
        link: int | None = None,
        sort: str | None = None,
        force_refresh: bool = False,
    ) -> list[dict[str, Any]]:
        """Busca cartas por múltiples filtros y devuelve su ficha completa (stats, sets e imágenes)."""
        params: dict[str, Any] = {
            "name": name,
            "fname": fname,
            "cardset": cardset,
            "type": card_type,
            "attribute": attribute,
            "race": race,
            "level": level,
            "scale": scale,
            "link": link,
            "sort": sort,
        }
        data = self._fetch_json("cardinfo.php", params=params, force_refresh=force_refresh)
        if isinstance(data, dict) and isinstance(data.get("data"), list):
            return data["data"]
        return []

    def to_engine_card(self, raw_card: dict[str, Any]) -> Card:
        """Convierte un registro del catálogo en un objeto Card del motor."""
        raw_type = str(raw_card.get("type", "monster")).lower()
        if "spell" in raw_type:
            mapped_type = "spell"
        elif "trap" in raw_type:
            mapped_type = "trap"
        elif "token" in raw_type:
            mapped_type = "token"
        else:
            mapped_type = "monster"

        images = raw_card.get("card_images") or []
        first_img = images[0] if images and isinstance(images[0], dict) else {}

        metadata: dict[str, Any] = {
            "passcode": raw_card.get("id"),
            "raw_type": raw_card.get("type"),
            "attribute": raw_card.get("attribute"),
            "race": raw_card.get("race"),
            "archetype": raw_card.get("archetype"),
            "desc": raw_card.get("desc"),
            "scale": raw_card.get("scale"),
            "link_markers": raw_card.get("linkmarkers") or [],
            "card_sets": raw_card.get("card_sets") or [],
            "images": images,
            "image_url": first_img.get("image_url"),
            "image_url_small": first_img.get("image_url_small"),
            "image_url_cropped": first_img.get("image_url_cropped"),
        }

        level_val = int(raw_card.get("level") or 0)
        rank_val = int(raw_card.get("level") or 0) if "xyz" in raw_type else 0
        link_val = int(raw_card.get("linkval") or 0)

        return Card(
            card_id=str(raw_card.get("id") or raw_card.get("name", "unknown")),
            name=str(raw_card.get("name", "Carta sin nombre")),
            card_type=mapped_type,
            card_subtype=str(raw_card.get("race") or "").lower() or None,
            atk=int(raw_card.get("atk") or 0),
            defense=int(raw_card.get("def") or 0),
            level=level_val if not rank_val else 0,
            rank=rank_val,
            link_rating=link_val,
            metadata=metadata,
        )

    def download_card_image(
        self,
        raw_card: dict[str, Any],
        variant: str = "image_url",
        image_index: int = 0,
    ) -> Path | None:
        """Descarga y guarda localmente la imagen/diseño de la carta para mostrarla o cachearla."""
        images = raw_card.get("card_images") or []
        if not images or image_index >= len(images):
            return None

        img_entry = images[image_index]
        url = img_entry.get(variant) or img_entry.get("image_url")
        if not url:
            return None

        card_id = str(raw_card.get("id") or "card")
        dest = self.images_dir / f"{card_id}_{image_index}_{variant}.jpg"
        if dest.exists():
            return dest

        req = Request(url, headers={"User-Agent": "CardTCGIA/1.0"})
        with urlopen(req, timeout=self.timeout) as resp:
            content = resp.read()

        dest.write_bytes(content)
        return dest

    def format_card_summary(self, raw_card: dict[str, Any]) -> str:
        """Formatea una ficha legible con estadísticas, tipo, nivel/rango, sets e imagen."""
        name = raw_card.get("name", "Desconocida")
        ctype = raw_card.get("type", "N/A")
        race = raw_card.get("race", "N/A")
        attr = raw_card.get("attribute")
        stats_parts = [f"Tipo: {ctype}", f"Raza/Subtipo: {race}"]
        if attr:
            stats_parts.append(f"Atributo: {attr}")
        if raw_card.get("atk") is not None:
            stats_parts.append(f"ATK: {raw_card.get('atk')}")
        if raw_card.get("def") is not None and "Link" not in str(ctype):
            stats_parts.append(f"DEF: {raw_card.get('def')}")
        if raw_card.get("level") is not None:
            label = "Rango" if "XYZ" in str(ctype).upper() else "Nivel"
            stats_parts.append(f"{label}: {raw_card.get('level')}")
        if raw_card.get("scale") is not None:
            stats_parts.append(f"Escala: {raw_card.get('scale')}")
        if raw_card.get("linkval") is not None:
            markers = ", ".join(raw_card.get("linkmarkers") or [])
            stats_parts.append(f"LINK-{raw_card.get('linkval')} [{markers}]")

        images = raw_card.get("card_images") or []
        art_url = images[0].get("image_url") if images else "Sin imagen"
        sets = raw_card.get("card_sets") or []
        set_names = ", ".join(sorted({s.get("set_name", "") for s in sets if s.get("set_name")})[:5])

        lines = [
            f"=== {name} (ID: {raw_card.get('id', 'N/A')}) ===",
            " | ".join(stats_parts),
            f"Ediciones/Sets: {set_names or 'No listados'}",
            f"Arte/Diseño: {art_url}",
            f"Texto: {raw_card.get('desc', '')}",
        ]
        return "\n".join(lines)
