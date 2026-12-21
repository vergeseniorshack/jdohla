# free signals: https://194-242-56-10.sslip.io/m/gh
﻿import argparse
from pathlib import Path

from card_tcg_ia.plugins.user_hub import PlayerHubService
from card_tcg_ia.plugins.duel_monsters.ygo_catalog import YGOCatalogClient


def render_hub_view(hub: PlayerHubService, deck_name: str | None = None, search_fname: str | None = None) -> None:
    overview = hub.build_unified_overview(sync_db=True)
    db_info = overview["db_status"]
    stats = overview["player_stats"]

    print("=" * 72)
    print(f"HUB UNIFICADO YU-GI-OH! | Jugador: {stats['username']} ({stats['region']}) | {stats['favorite_platform']}")
    print(
        f"Catálogo DB: v{db_info.get('current_version') or '?'} "
        f"(Actualizado: {db_info.get('last_update') or 'N/A'})"
    )
    print(
        f"Estadísticas: {stats['wins']}W-{stats['losses']}L ({stats['winrate_pct']}% WR) | "
        f"Mazos: {stats['decks_count']} | Colección: {stats['unique_collection_cards']} únicas "
        f"({stats['total_collection_copies']} copias)"
    )
    print("=" * 72)

    print("\n[MAZOS REGISTRADOS]")
    if not overview["decks"]:
        print("  Sin mazos importados aún.")
    for d in overview["decks"]:
        print(f"  - {d.get('name')} ({d.get('total_cards')} cartas | origen: {d.get('source')})")

    target_deck = deck_name or (overview["decks"][0]["name"] if overview["decks"] else None)
    if target_deck:
        print(f"\n[DETALLE MAZO: {target_deck}]")
        for item in hub.enrich_deck(target_deck, download_art=False):
            stat_txt = ""
            if item["atk"] is not None:
                stat_txt = f" | ATK {item['atk']}/DEF {item['def']} | Lv {item['level']}"
            print(f"  - {item['qty']}x {item['name']} ({item['type']}){stat_txt}")
            if item["image_url"]:
                print(f"    Arte: {item['image_url']}")

    print("\n[TORNEOS, RONDAS Y CLASIFICACIONES]")
    for t in overview["tournaments"]:
        print(
            f"  - [{t.get('scope', '').upper()}] {t.get('name')} "
            f"(ID: {t.get('tournament_id')} | Estado: {t.get('status')})"
        )
        for r in t.get("rounds", []):
            print(
                f"      Ronda {r.get('round_number')}: vs {r.get('opponent')} "
                f"-> {r.get('result')} ({r.get('score')})"
            )
        for s in t.get("standings", [])[:5]:
            print(
                f"      #{s.get('rank')} {s.get('player')} — {s.get('points')} pts ({s.get('record')})"
            )

    if search_fname:
        print(f"\n[BUSCADOR DE CATÁLOGO: '{search_fname}']")
        cards = hub.catalog.search_cards(fname=search_fname)
        for c in cards[:3]:
            print(hub.catalog.format_card_summary(c))
            print("-" * 50)


def main() -> int:
    parser = argparse.ArgumentParser(description="Vista unificada de perfil, mazos, catálogo y torneos Yu-Gi-Oh!")
    parser.add_argument("--username", help="Actualiza el nombre del jugador")
    parser.add_argument("--region", help="Actualiza la región del jugador (ej. Nacional / Internacional)")
    parser.add_argument("--platform", help="Actualiza plataforma móvil/TCG (ej. Master Duel / Duel Links)")
    parser.add_argument("--import-deck", help="Nombre del mazo a importar")
    parser.add_argument("--deck-file", help="Ruta a archivo de texto con la lista del mazo (ej. 3x Dark Magician)")
    parser.add_argument("--deck-text", help="Texto de lista de mazo separado por punto y coma ';'")
    parser.add_argument("--view-deck", help="Muestra el detalle enriquecido de un mazo concreto")
    parser.add_argument("--add-round", nargs=4, metavar=("TOURNAMENT_ID", "ROUND", "OPPONENT", "RESULT_SCORE"), help="Registra ronda: id ronda rival W-2-1")
    parser.add_argument("--search", help="Busca cartas en el catálogo dentro de la misma vista")
    args = parser.parse_args()

    hub = PlayerHubService()

    if args.username or args.region or args.platform:
        hub.update_profile(username=args.username, region=args.region, favorite_platform=args.platform)

    if args.import_deck:
        raw = ""
        if args.deck_file and Path(args.deck_file).exists():
            raw = Path(args.deck_file).read_text(encoding="utf-8")
        elif args.deck_text:
            raw = args.deck_text.replace(";", "\n")
        if raw.strip():
            hub.import_decklist_text(deck_name=args.import_deck, raw_text=raw)

    if args.add_round:
        tid, rnd_s, opp, res_score = args.add_round
        parts = res_score.split("-", 1)
        res = parts[0]
        score = parts[1] if len(parts) > 1 else ""
        hub.add_tournament_round(tournament_id=tid, round_number=int(rnd_s), opponent=opp, result=res, score=score)

    render_hub_view(hub=hub, deck_name=args.view_deck, search_fname=args.search)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
