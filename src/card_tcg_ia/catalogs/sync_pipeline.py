# free signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Literal

SupportedTcgId = Literal["duel_monsters", "pokemon", "magic"]


def compute_payload_checksum(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass
class CatalogSnapshot:
    tcg_id: SupportedTcgId
    source_name: str
    source_version: str
    sets: list[dict] = field(default_factory=list)
    cards: list[dict] = field(default_factory=list)
    legality_rules: list[dict] = field(default_factory=list)


class AutoCatalogSyncPipeline:
    """Upsert idempotente por checksum para expansiones, cartas y legalidad multi-TCG."""

    def __init__(self, cache_invalidator=None) -> None:
        self._sets: dict[tuple[str, str], dict] = {}
        self._cards: dict[tuple[str, str], dict] = {}
        self._legality: dict[tuple[str, str, str], dict] = {}
        self._runs: list[dict] = []
        self._cache_invalidator = cache_invalidator

    def sync_snapshot(self, snapshot: CatalogSnapshot) -> dict:
        sets_upserted = 0
        cards_upserted = 0
        legality_upserted = 0
        unchanged_skipped = 0

        for s in snapshot.sets:
            ext_id = str(s["external_set_id"])
            checksum = compute_payload_checksum(s)
            key = (snapshot.tcg_id, ext_id)
            prev = self._sets.get(key)
            if prev and prev.get("checksum") == checksum:
                unchanged_skipped += 1
                continue
            self._sets[key] = {**s, "tcg_id": snapshot.tcg_id, "checksum": checksum}
            sets_upserted += 1

        for c in snapshot.cards:
            ext_id = str(c["external_card_id"])
            checksum = compute_payload_checksum(c)
            key = (snapshot.tcg_id, ext_id)
            prev = self._cards.get(key)
            if prev and prev.get("checksum") == checksum:
                unchanged_skipped += 1
                continue
            self._cards[key] = {**c, "tcg_id": snapshot.tcg_id, "checksum": checksum}
            cards_upserted += 1

        for rule in snapshot.legality_rules:
            ext_card_id = str(rule["external_card_id"])
            fmt_id = str(rule["format_id"])
            checksum = compute_payload_checksum(rule)
            key = (snapshot.tcg_id, ext_card_id, fmt_id)
            prev = self._legality.get(key)
            if prev and prev.get("checksum") == checksum:
                unchanged_skipped += 1
                continue
            self._legality[key] = {**rule, "tcg_id": snapshot.tcg_id, "checksum": checksum}
            legality_upserted += 1

        if (sets_upserted + cards_upserted + legality_upserted) > 0 and self._cache_invalidator:
            self._cache_invalidator(snapshot.tcg_id)

        run_record = {
            "tcg_id": snapshot.tcg_id,
            "source_name": snapshot.source_name,
            "source_version": snapshot.source_version,
            "sets_upserted": sets_upserted,
            "cards_upserted": cards_upserted,
            "legality_upserted": legality_upserted,
            "unchanged_skipped": unchanged_skipped,
            "synced_at": datetime.now(timezone.utc).isoformat(),
        }
        self._runs.append(run_record)
        return run_record

    def get_card_legality(self, tcg_id: SupportedTcgId, card_id: str, format_id: str) -> dict | None:
        return self._legality.get((tcg_id, card_id, format_id))