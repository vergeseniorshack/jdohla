# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
import argparse
from typing import Any

from rich.console import Console

from card_tcg_ia import __version__
from card_tcg_ia.ai.narrator import AnimeNarrator
from card_tcg_ia.ai.strategist import HeuristicStrategist
from card_tcg_ia.core.engine import GameEngine
from card_tcg_ia.core.events import EventBus, GameEvent
from card_tcg_ia.core.models import Card, GameState, PlayerState
from card_tcg_ia.core.tcg_selector import (
    format_tcg_info_panel,
    load_tcg_context,
    resolve_tcg_choice,
)
from card_tcg_ia.plugins import get_plugin
from card_tcg_ia.plugins.base import TCGPlugin
from card_tcg_ia.plugins.duel_monsters import DuelMonsterPlugin
from card_tcg_ia.plugins.generic import GenericTCGPlugin
from card_tcg_ia.plugins.magic.plugin import MagicPlugin
from card_tcg_ia.ui.cli import DuelCLI

console = Console()

PLUGINS: dict[str, type[TCGPlugin]] = {
    "duel_monsters": DuelMonsterPlugin,
    "pokemon": get_plugin("pokemon"),
    "magic": MagicPlugin,
    "generic": GenericTCGPlugin,
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Simulación CLI multi-TCG con IA.")
    parser.add_argument(
        "--tcg",
        default=None,
        help=(
            "TCG a utilizar: 1/duel_monsters (Yu-Gi-Oh! Trading Card Game), "
            "2/pokemon (Pokémon Trading Card Game), 3/magic (Magic: The Gathering) o generic. "
            "Si se omite, se muestra el selector interactivo al inicio."
        ),
    )
    return parser.parse_args()


def _select_tcg_context(cli: DuelCLI, raw_tcg: str | None) -> dict[str, Any]:
    if raw_tcg:
        chosen = resolve_tcg_choice(raw_tcg)
        if chosen is not None:
            ctx = load_tcg_context(chosen.tcg_id)
            cli.render_header(f"{chosen.full_name} — INICIADO", __version__)
            console.print(format_tcg_info_panel(chosen))
            return ctx
        console.print(
            f"[yellow]Opción '{raw_tcg}' no reconocida; abriendo selector interactivo.[/yellow]"
        )

    cli.render_header("SISTEMA DE DUELO MULTI-TCG — SELECTOR INICIAL", __version__)
    return cli.select_tcg_interactive(input_func=input)


def _create_tcg_state(tcg_id: str, plugin: TCGPlugin, event_bus: EventBus) -> GameState:
    if tcg_id == "magic" and isinstance(plugin, MagicPlugin):
        state = plugin.create_initial_state(
            player_names=["Akira", "Kuro"],
            starting_life=20,
            event_bus=event_bus,
        )
        state.players["p1"].zones["library"].cards.append(
            Card(
                card_id="m-01",
                name="Shivan Dragon",
                card_type="creature",
                atk=5,
                defense=5,
                metadata={"entered_turn": 0, "toughness": 5, "keywords": ["flying"]},
            )
        )
        state.players["p2"].zones["library"].cards.append(
            Card(
                card_id="m-02",
                name="Air Elemental",
                card_type="creature",
                atk=4,
                defense=4,
                metadata={"entered_turn": 0, "toughness": 4, "keywords": ["flying"]},
            )
        )
        return state

    if tcg_id == "pokemon" and hasattr(plugin, "make_pokemon_card") and hasattr(plugin, "make_basic_energy"):
        state = plugin.create_initial_state(
            game_id="duel-003",
            p1_name="Akira",
            p2_name="Kuro",
        )
        p1_mon = plugin.make_pokemon_card("p-01", "Charmander", hp=70, pokemon_type="fire")
        p2_mon = plugin.make_pokemon_card("p-02", "Squirtle", hp=70, pokemon_type="water")
        state.players["p1"].zones["active"].cards.append(p1_mon)
        state.players["p2"].zones["active"].cards.append(p2_mon)
        for i in range(6):
            state.players["p1"].zones["prizes"].cards.append(
                plugin.make_basic_energy(f"pz1-{i}", "fire")
            )
            state.players["p2"].zones["prizes"].cards.append(
                plugin.make_basic_energy(f"pz2-{i}", "water")
            )
        for i in range(10):
            state.players["p1"].zones["deck"].cards.append(
                plugin.make_basic_energy(f"dk1-{i}", "fire")
            )
            state.players["p2"].zones["deck"].cards.append(
                plugin.make_basic_energy(f"dk2-{i}", "water")
            )
        return state

    state = plugin.create_initial_state(game_id="duel-003", p1_name="Akira", p2_name="Kuro")
    state.players["p1"].zones["deck"].cards.append(
        Card(card_id="c-01", name="Dragón del Alba", card_type="unit", atk=1500, defense=1200)
    )
    state.players["p2"].zones["deck"].cards.append(
        Card(card_id="c-02", name="Sombra de Medianoche", card_type="unit", atk=1300, defense=1000)
    )
    return state


def evaluate_plugin_victory(
    plugin: Any,
    state: GameState,
    deck_out_player_id: str | None = None,
) -> tuple[PlayerState | None, str | None]:
    """Evalúa victoria de forma compatible entre plugins de Magic, Duel Monsters y Pokémon."""
    if not hasattr(plugin, "check_victory"):
        return None, None

    tcg_name = getattr(plugin, "tcg_id", None) or getattr(plugin, "game_id", "")
    if tcg_name == "pokemon":
        return plugin.check_victory(state)

    if tcg_name == "duel_monsters":
        try:
            winner = plugin.check_victory(state, deck_out_player_id=deck_out_player_id)
        except TypeError:
            winner = plugin.check_victory(state)
        if winner is not None:
            reason = "deck_out" if deck_out_player_id else "lp_zero"
            return winner, reason
        return None, None

    winner = plugin.check_victory(state)
    if winner is not None:
        return winner, "life_zero"
    return None, None


def step_plugin_turn(plugin: Any, state: GameState, event_bus: Any = None) -> GameState:
    """Avanza el turno/fase delegando las reglas específicas de cada TCG cuando estén disponibles."""
    tcg_name = getattr(plugin, "tcg_id", None) or getattr(plugin, "game_id", "")

    if tcg_name == "pokemon" and hasattr(plugin, "advance_turn"):
        return plugin.advance_turn(state, event_bus=event_bus)

    if tcg_name == "duel_monsters" and hasattr(plugin, "next_phase"):
        current = getattr(state, "phase", "draw")
        next_p = plugin.next_phase(current)
        state.phase = next_p
        if next_p == "draw":
            state.turn += 1
            player_ids = list(state.players.keys())
            if player_ids:
                curr_idx = (
                    player_ids.index(state.active_player_id)
                    if state.active_player_id in player_ids
                    else 0
                )
                state.active_player_id = player_ids[(curr_idx + 1) % len(player_ids)]
            for p in state.players.values():
                if isinstance(getattr(p, "resources", None), dict):
                    p.resources.pop("normal_summoned_turn", None)
                if isinstance(getattr(p, "flags", None), dict):
                    p.flags.pop("normal_summoned_turn", None)
                if isinstance(getattr(p, "metadata", None), dict):
                    p.metadata.pop("normal_summoned_turn", None)
                field_zone = p.zones.get("field")
                if field_zone:
                    for c in field_zone.cards:
                        c.metadata.pop("attacked_turn", None)
        return state

    if hasattr(plugin, "advance_phase"):
        try:
            return plugin.advance_phase(state, event_bus=event_bus)
        except TypeError:
            return plugin.advance_phase(state)

    return state


def _advance_until_battle(engine: GameEngine, plugin: TCGPlugin) -> None:
    """Avanza fases hasta llegar a batalla (o 'end' si el plugin no usa fase de batalla)."""
    visited: set[str] = set()
    while engine.state.phase not in ("battle", "combat", "end") and engine.state.phase not in visited:
        visited.add(engine.state.phase)
        engine.advance_phase(plugin.next_phase(engine.state.phase))


def _report_victory_if_any(plugin: TCGPlugin, state: GameState) -> None:
    winner, reason = evaluate_plugin_victory(plugin, state)
    if winner is not None:
        console.print(f"[bold green]Ganador: {winner.name} ({winner.player_id}) — motivo: {reason}[/bold green]")


def main() -> None:
    args = parse_args()
    cli = DuelCLI(console=console)
    ctx = _select_tcg_context(cli, args.tcg)

    tcg_id: str = ctx["tcg_id"]
    plugin: TCGPlugin = ctx["plugin"]
    bus = EventBus()
    strategist = HeuristicStrategist()

    state = _create_tcg_state(tcg_id=tcg_id, plugin=plugin, event_bus=bus)

    def enrich_event(event: GameEvent) -> None:
        if event.actor_id and event.actor_id in state.players:
            event.payload.setdefault("actor_name", state.players[event.actor_id].name)
        if "to_zone" in event.payload:
            event.payload.setdefault("zone_label", plugin.format_label(str(event.payload["to_zone"])))
        if "to_phase" in event.payload:
            event.payload.setdefault("phase_label", plugin.format_label(str(event.payload["to_phase"])))
        if "phase" in event.payload:
            event.payload.setdefault("phase_label", plugin.format_label(str(event.payload["phase"])))

    for ev_type in (
        "TURN_STARTED",
        "PHASE_CHANGED",
        "CARD_DRAWN",
        "CARD_PLAYED",
        "DECK_EMPTY",
        "DAMAGE_DEALT",
        "TURN_ENDED",
    ):
        bus.subscribe(ev_type, enrich_event)

    narrator = AnimeNarrator(event_bus=bus)
    engine = GameEngine(state=state, event_bus=bus)
    cli.render_header(f"SISTEMA DE DUELO MULTI-TCG INICIADO ({ctx['full_name']})", __version__)

    if tcg_id == "magic" and isinstance(plugin, MagicPlugin):
        engine.state.turn = 2
        engine.state.phase = "combat"
        p1_lib = engine.state.players["p1"].zones["library"].cards
        if p1_lib:
            atk_card = p1_lib.pop(0)
            atk_card.metadata["entered_turn"] = 1
            engine.state.players["p1"].zones["battlefield"].cards.append(atk_card)
            plugin.declare_attackers(engine.state, [atk_card.card_id], event_bus=bus)
            plugin.declare_blockers(engine.state, {atk_card.card_id: []}, event_bus=bus)
            plugin.resolve_combat_damage(engine.state, defender_id="p2", event_bus=bus)
    else:
        engine.draw_card("p1")
        engine.advance_phase(plugin.next_phase(engine.state.phase))
        suggestion = strategist.suggest_move(engine.state, "p1")
        if suggestion.action_type == "PLAY_CARD" and suggestion.card_id:
            engine.play_card("p1", suggestion.card_id)

        _advance_until_battle(engine, plugin)
        if engine.state.phase in ("battle", "combat") and suggestion.card_id:
            engine.attack("p1", suggestion.card_id, "p2")

        while engine.state.phase != "end":
            engine.advance_phase(plugin.next_phase(engine.state.phase))

        engine.end_turn("p2", first_phase="draw")
        engine.draw_card("p2")
        engine.advance_phase(plugin.next_phase(engine.state.phase))
        p2_suggestion = strategist.suggest_move(engine.state, "p2")
        if p2_suggestion.action_type == "PLAY_CARD" and p2_suggestion.card_id:
            engine.play_card("p2", p2_suggestion.card_id)

    _report_victory_if_any(plugin, engine.state)
    cli.render_state_summary(engine.state)
    for line in narrator.history:
        cli.render_narration(line)

    while True:
        print(f"\nAcciones disponibles para {ctx['full_name']}:")
        print("  1) Ver información, zonas y mecánicas del TCG")
        print("  2) Ver estado actual del duelo y narración")
        print("  3) Cambiar de TCG")
        print("  4) Salir")
        accion = input("Elige una acción (1-4): ").strip()

        if accion == "1":
            console.print(format_tcg_info_panel(ctx["option"]))
        elif accion == "2":
            _report_victory_if_any(plugin, engine.state)
            cli.render_state_summary(engine.state)
            for line in narrator.history:
                cli.render_narration(line)
        elif accion == "3":
            ctx = cli.select_tcg_interactive(input_func=input)
            tcg_id = ctx["tcg_id"]
            plugin = ctx["plugin"]
            state = _create_tcg_state(tcg_id=tcg_id, plugin=plugin, event_bus=bus)
            engine = GameEngine(state=state, event_bus=bus)
            cli.render_header(f"SISTEMA DE DUELO MULTI-TCG INICIADO ({ctx['full_name']})", __version__)
        elif accion == "4":
            break


if __name__ == "__main__":
    main()