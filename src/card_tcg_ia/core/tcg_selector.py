# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from card_tcg_ia.plugins import get_plugin


@dataclass(frozen=True)
class TCGOption:
    """Definición completa de un TCG disponible en la aplicación."""

    index: int
    tcg_id: str
    full_name: str
    short_label: str
    resource_label: str
    default_starting_life: int
    zones_summary: tuple[str, ...]
    mechanics_summary: str
    catalog_name: str
    aliases: tuple[str, ...]


TCG_OPTIONS: tuple[TCGOption, ...] = (
    TCGOption(
        index=1,
        tcg_id="duel_monsters",
        full_name="Yu-Gi-Oh! Trading Card Game",
        short_label="Yu-Gi-Oh!",
        resource_label="LP (Life Points)",
        default_starting_life=8000,
        zones_summary=("Deck", "Hand", "Main Monster Zone", "Spell & Trap Zone", "GY", "Banished", "Extra Deck"),
        mechanics_summary="Fases de turno (Draw, Standby, Main 1, Battle, Main 2, End), invocación normal/especial, cadenas (LIFO) y cálculo de ATK/DEF.",
        catalog_name="YGOPRODeck",
        aliases=("1", "ygo", "yu-gi-oh", "yugioh", "duel_monsters", "duel monsters"),
    ),
    TCGOption(
        index=2,
        tcg_id="pokemon",
        full_name="Pokémon Trading Card Game",
        short_label="Pokémon TCG",
        resource_label="Prize Cards / HP",
        default_starting_life=6,
        zones_summary=("Deck", "Hand", "Active Spot", "Bench", "Prize Cards", "Discard Pile", "Lost Zone"),
        mechanics_summary="Turnos con Draw, Main y Attack; Pokémon Activo y Banca, energías, debilidades/resistencias y cartas de Premio.",
        catalog_name="Pokémon TCG API",
        aliases=("2", "pokemon", "pokémon", "ptcg", "pkmn"),
    ),
    TCGOption(
        index=3,
        tcg_id="magic",
        full_name="Magic: The Gathering",
        short_label="Magic: The Gathering",
        resource_label="Life (Vidas)",
        default_starting_life=20,
        zones_summary=("Library", "Hand", "Battlefield", "Graveyard", "Exile", "Stack", "Command"),
        mechanics_summary="Fases (Beginning, Precombat Main, Combat, Postcombat Main, Ending), reserva de maná, Pila (LIFO), prioridad y palabras clave de combate.",
        catalog_name="Scryfall",
        aliases=("3", "magic", "mtg", "magic: the gathering"),
    ),
)


def list_tcg_options() -> list[TCGOption]:
    """Devuelve las opciones de TCG en el orden establecido (1. Yu-Gi-Oh!, 2. Pokémon, 3. Magic)."""
    return list(TCG_OPTIONS)


def resolve_tcg_choice(raw_choice: str | int) -> TCGOption | None:
    """Resuelve una elección por número (1-3), tcg_id, nombre completo o alias."""
    if isinstance(raw_choice, int):
        for opt in TCG_OPTIONS:
            if opt.index == raw_choice:
                return opt
        return None

    normalized = str(raw_choice).strip().lower()
    if not normalized:
        return None

    for opt in TCG_OPTIONS:
        if normalized == str(opt.index) or normalized == opt.tcg_id.lower() or normalized == opt.full_name.lower():
            return opt
        if normalized in opt.aliases:
            return opt
    return None


def get_tcg_option_by_id(tcg_id: str) -> TCGOption | None:
    """Obtiene la configuración completa de un TCG a partir de su identificador."""
    key = tcg_id.strip().lower()
    for opt in TCG_OPTIONS:
        if opt.tcg_id.lower() == key or key in opt.aliases:
            return opt
    return None


def load_tcg_context(tcg_id: str) -> dict[str, Any]:
    """Carga el plugin, configuración y metadatos de interfaz/mecánicas para el TCG elegido."""
    option = get_tcg_option_by_id(tcg_id)
    if option is None:
        raise ValueError(f"TCG no soportado: {tcg_id}")

    plugin = get_plugin(option.tcg_id)
    return {
        "option": option,
        "tcg_id": option.tcg_id,
        "full_name": option.full_name,
        "plugin": plugin,
        "starting_life": option.default_starting_life,
        "resource_label": option.resource_label,
        "zones": list(option.zones_summary),
        "mechanics_summary": option.mechanics_summary,
        "catalog_name": option.catalog_name,
    }


def format_tcg_menu_text() -> str:
    """Genera el texto formateado del menú inicial de selección de TCG."""
    lines = ["Selecciona el TCG con el que deseas iniciar la interfaz:"]
    for opt in TCG_OPTIONS:
        lines.append(f"  {opt.index}) {opt.full_name} — Catálogo: {opt.catalog_name}")
    return "\n".join(lines)


def format_tcg_info_panel(option: TCGOption) -> str:
    """Genera un resumen informativo de mecánicas, zonas y recurso inicial del TCG seleccionado."""
    zones_str = ", ".join(option.zones_summary)
    return (
        f"Juego activo: {option.full_name}\n"
        f"Recurso principal: {option.resource_label} (base: {option.default_starting_life})\n"
        f"Catálogo: {option.catalog_name}\n"
        f"Zonas: {zones_str}\n"
        f"Mecánicas: {option.mechanics_summary}"
    )


def prompt_tcg_selection(input_func: Any = input, max_attempts: int = 3) -> TCGOption:
    """Solicita interactivamente al usuario elegir entre 1) Yu-Gi-Oh!, 2) Pokémon y 3) Magic."""
    print(format_tcg_menu_text())
    for _ in range(max_attempts):
        raw = input_func("Elige una opción (1-3 o nombre): ")
        selected = resolve_tcg_choice(raw)
        if selected is not None:
            return selected
        print("Selección no válida. Ingresa 1, 2 o 3 (o el nombre del TCG).")
    return TCG_OPTIONS[0]