# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from collections.abc import Iterable
from typing import Any


class DeckLegalityError(ValueError):
    """Se lanza cuando un mazo contiene cartas prohibidas o rotadas en el formato."""

    def __init__(self, tcg_id: str, format_id: str, violations: list[dict[str, Any]]) -> None:
        self.tcg_id = tcg_id
        self.format_id = format_id
        self.violations = violations
        summary = ", ".join(
            f"{v['card_id']} ({v['status']})" for v in violations
        )
        super().__init__(f"Illegal cards for {tcg_id}/{format_id}: {summary}")


def validate_deck_legality(
    *,
    tcg_id: str,
    format_id: str,
    card_ids: Iterable[str],
    legality_lookup: Any,
) -> None:
    """
    Valida cartas contra el catálogo sincronizado.
    `legality_lookup` puede ser un objeto con `get_card_legality(tcg_id, card_id, format_id)`
    o un callable que devuelva un dict/objeto con `status` y `max_copies`.
    """
    blocked_statuses = {"banned", "rotated"}
    violations: list[dict[str, Any]] = []
    counts: dict[str, int] = {}

    for raw_id in card_ids:
        card_id = str(raw_id).strip()
        if not card_id:
            continue
        counts[card_id] = counts.get(card_id, 0) + 1

    for card_id, copies in counts.items():
        if hasattr(legality_lookup, "get_card_legality"):
            entry = legality_lookup.get_card_legality(tcg_id, card_id, format_id)
        elif callable(legality_lookup):
            entry = legality_lookup(tcg_id, card_id, format_id)
        else:
            entry = None

        if not entry:
            continue

        status = (
            entry.get("status")
            if isinstance(entry, dict)
            else getattr(entry, "status", None)
        )
        max_copies = (
            entry.get("max_copies")
            if isinstance(entry, dict)
            else getattr(entry, "max_copies", None)
        )

        status_norm = str(status or "").lower()
        if status_norm in blocked_statuses:
            violations.append(
                {"card_id": card_id, "status": status_norm, "copies": copies, "max_copies": max_copies}
            )
        elif isinstance(max_copies, int) and max_copies >= 0 and copies > max_copies:
            violations.append(
                {
                    "card_id": card_id,
                    "status": f"exceeds_max_copies({max_copies})",
                    "copies": copies,
                    "max_copies": max_copies,
                }
            )

    if violations:
        raise DeckLegalityError(tcg_id, format_id, violations)