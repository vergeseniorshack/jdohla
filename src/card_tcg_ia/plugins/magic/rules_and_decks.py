# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field


BASIC_LANDS: frozenset[str] = frozenset(
    {
        "Plains",
        "Island",
        "Swamp",
        "Mountain",
        "Forest",
        "Wastes",
        "Snow-Covered Plains",
        "Snow-Covered Island",
        "Snow-Covered Swamp",
        "Snow-Covered Mountain",
        "Snow-Covered Forest",
        "Snow-Covered Wastes",
    }
)

MAGIC_COLORS: frozenset[str] = frozenset({"W", "U", "B", "R", "G"})


@dataclass
class DeckValidationResult:
    valid: bool
    format_name: str
    main_count: int
    sideboard_count: int
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def get_starting_life_for_format(format_name: str, multiplayer: bool = False) -> int:
    fmt = format_name.strip().lower()
    if fmt == "commander":
        return 40 if multiplayer or True else 20
    if fmt == "brawl":
        return 25
    return 20


def validate_magic_deck(
    main_deck: list[str],
    format_name: str = "standard",
    sideboard: list[str] | None = None,
    commanders: list[str] | None = None,
    commander_color_identity: set[str] | None = None,
    card_color_identities: dict[str, set[str]] | None = None,
    unlimited_cards: set[str] | None = None,
) -> DeckValidationResult:
    """Valida mazos de Magic (60 cartas, 40 limitado o Commander 100 cartas) y sideboard."""
    fmt = format_name.strip().lower()
    side = sideboard or []
    cmds = commanders or []
    identity_map = card_color_identities or {}
    unlimited = {name.strip() for name in (unlimited_cards or set())}

    errors: list[str] = []
    warnings: list[str] = []

    main_count = len(main_deck) + len(cmds)
    side_count = len(side)

    if len(side) > 15:
        errors.append(f"Sideboard excede el maximo de 15 cartas ({len(side)}).")

    counts = Counter(name.strip() for name in main_deck if name.strip())

    if fmt == "commander":
        if len(cmds) not in (1, 2):
            errors.append(f"Commander requiere 1 o 2 comandantes (recibidos: {len(cmds)}).")
        if main_count != 100:
            errors.append(
                f"El mazo de Commander (incluyendo comandante) debe tener 100 cartas (tiene {main_count})."
            )
        if len(side) > 0:
            warnings.append("En Commander estandar normalmente no se usa sideboard de 15 cartas.")

        all_cards_counter = Counter(counts)
        for cmd in cmds:
            all_cards_counter[cmd.strip()] += 1

        for card_name, qty in all_cards_counter.items():
            if card_name in BASIC_LANDS or card_name in unlimited:
                continue
            if qty > 1:
                errors.append(f"Formato singleton: '{card_name}' aparece {qty} veces (maximo 1).")

        if commander_color_identity is not None:
            allowed_colors = {c.upper() for c in commander_color_identity if c.upper() in MAGIC_COLORS}
            for card_name in all_cards_counter:
                card_colors = {c.upper() for c in identity_map.get(card_name, set())}
                disallowed = card_colors - allowed_colors
                if disallowed:
                    errors.append(
                        f"'{card_name}' tiene identidad de color {sorted(disallowed)} fuera de la del comandante."
                    )
    elif fmt in ("draft", "sealed", "limited"):
        if len(main_deck) < 40:
            errors.append(f"Mazo limitado requiere al menos 40 cartas (tiene {len(main_deck)}).")
    else:
        if len(main_deck) < 60:
            errors.append(f"Mazo construido requiere al menos 60 cartas (tiene {len(main_deck)}).")
        if len(main_deck) > 250:
            warnings.append("Mazo con mas de 250 cartas; verifica barajado y consistencia.")

        combined = Counter(counts)
        for card_name in side:
            combined[card_name.strip()] += 1

        for card_name, qty in combined.items():
            if card_name in BASIC_LANDS or card_name in unlimited:
                continue
            if qty > 4:
                errors.append(
                    f"Maximo 4 copias entre mazo principal y sideboard para '{card_name}' (tiene {qty})."
                )

    return DeckValidationResult(
        valid=len(errors) == 0,
        format_name=fmt,
        main_count=main_count,
        sideboard_count=side_count,
        errors=errors,
        warnings=warnings,
    )