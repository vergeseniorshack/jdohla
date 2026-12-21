# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
﻿import argparse
import os
import sys
from typing import Any

from card_tcg_ia.plugins.duel_monsters.ygo_catalog import YGOCatalogClient


def _open_image(path_str: str) -> None:
    if sys.platform.startswith("win"):
        os.startfile(path_str)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        os.system(f'open "{path_str}"')
    else:
        os.system(f'xdg-open "{path_str}" >/dev/null 2>&1 &')


def run_search(args: argparse.Namespace, client: YGOCatalogClient | None = None) -> list[dict[str, Any]]:
    catalog = client or YGOCatalogClient()

    if args.list_sets:
        sets = catalog.list_sets(force_refresh=args.refresh)
        limit = args.limit if args.limit > 0 else len(sets)
        for item in sets[:limit]:
            print(
                f"- {item.get('set_name')} | Código: {item.get('set_code')} | "
                f"Cartas: {item.get('num_of_cards')} | Fecha: {item.get('tcg_date')}"
            )
        print(f"\nTotal expansiones mostradas: {min(limit, len(sets))} de {len(sets)}")
        return sets

    cards = catalog.search_cards(
        name=args.name,
        fname=args.fname,
        cardset=args.set,
        card_type=args.type,
        attribute=args.attribute,
        race=args.race,
        level=args.level,
        scale=args.scale,
        link=args.link,
        sort=args.sort,
        force_refresh=args.refresh,
    )

    if not cards:
        print("No se encontraron cartas con esos filtros.")
        return []

    limit = args.limit if args.limit > 0 else len(cards)
    for idx, card in enumerate(cards[:limit], start=1):
        print(f"\n[{idx}/{min(limit, len(cards))}]")
        print(catalog.format_card_summary(card))
        if args.download_art or args.open_art:
            img_path = catalog.download_card_image(card)
            if img_path is not None:
                print(f"Imagen guardada en: {img_path}")
                if args.open_art and idx == 1:
                    _open_image(str(img_path))

    print(f"\nMostrando {min(limit, len(cards))} de {len(cards)} cartas encontradas.")
    return cards


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Buscador y catálogo de Yu-Gi-Oh! (YGOPRODeck API)")
    parser.add_argument("--name", help="Nombre exacto de la carta")
    parser.add_argument("--fname", help="Búsqueda parcial en el nombre (ej. 'Blue-Eyes' o 'Slifer')")
    parser.add_argument("--set", help="Nombre de expansión o edición (ej. 'Legend of Blue Eyes White Dragon')")
    parser.add_argument("--type", help="Tipo de carta (ej. 'Normal Monster', 'Effect Monster', 'Spell Card', 'Trap Card', 'XYZ Monster', 'Link Monster', 'Pendulum Effect Monster')")
    parser.add_argument("--attribute", help="Atributo (DARK, LIGHT, WATER, FIRE, EARTH, WIND, DIVINE)")
    parser.add_argument("--race", help="Raza/Subtipo (Dragon, Spellcaster, Warrior, Normal, Field, Quick-Play, Counter, etc.)")
    parser.add_argument("--level", type=int, help="Nivel o Rango")
    parser.add_argument("--scale", type=int, help="Escala de Péndulo")
    parser.add_argument("--link", type=int, help="Valor de Enlace (Link Rating)")
    parser.add_argument("--sort", help="Ordenamiento (atk, def, name, level, new)")
    parser.add_argument("--limit", type=int, default=5, help="Máximo de resultados a mostrar (0 para todos)")
    parser.add_argument("--list-sets", action="store_true", help="Lista expansiones y ediciones disponibles")
    parser.add_argument("--download-art", action="store_true", help="Descarga y cachea la imagen de cada carta mostrada")
    parser.add_argument("--open-art", action="store_true", help="Descarga y abre la imagen de la primera carta encontrada")
    parser.add_argument("--refresh", action="store_true", help="Ignora la caché local y consulta de nuevo la API")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    run_search(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
