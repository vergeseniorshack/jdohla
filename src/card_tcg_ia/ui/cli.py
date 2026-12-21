# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from rich.console import Console
from rich.panel import Panel
from card_tcg_ia.ai.narrator import NarrationLine
from card_tcg_ia.core.models import GameState
from typing import Any


class DuelCLI:
    """Interfaz base en consola para visualizar el duelo y la narración."""

    def __init__(self, console: Console | None = None) -> None:
        self.console = console or Console()

    def render_header(self, title: str, version: str) -> None:
        self.console.print(
            Panel.fit(
                f"[bold cyan]{title}[/bold cyan]\n[dim]Versión del núcleo: {version}[/dim]",
                border_style="bright_blue",
            )
        )

    def render_state_summary(self, state: GameState) -> None:
        active_name = (
            state.players[state.active_player_id].name
            if state.active_player_id in state.players
            else state.active_player_id
        )
        lines = [
            f"[bold]Partida:[/bold] {state.game_id} | [bold]TCG:[/bold] {state.tcg_id}",
            f"[bold]Turno:[/bold] {state.turn} | [bold]Fase:[/bold] {state.phase} | [bold]Turno de:[/bold] {active_name}",
        ]
        for pid, player in state.players.items():
            if state.tcg_id == "magic":
                lib_count = len(player.zones["library"].cards) if "library" in player.zones else 0
                hand_count = len(player.zones["hand"].cards) if "hand" in player.zones else 0
                bf_count = len(player.zones["battlefield"].cards) if "battlefield" in player.zones else 0
                life = player.resources.get("life", 20)
                lines.append(
                    f"• [bold]{player.name}[/bold] ({pid}) [dim]Vidas: {life}[/dim] — "
                    f"biblioteca={lib_count}, mano={hand_count}, campo={bf_count}"
                )
                continue

            deck_count = len(player.zones["deck"].cards) if "deck" in player.zones else 0
            hand_count = len(player.zones["hand"].cards) if "hand" in player.zones else 0
            field_count = len(player.zones["field"].cards) if "field" in player.zones else 0
            lp = player.resources.get("lp", "-")
            lines.append(
                f"• [bold]{player.name}[/bold] ({pid}) [dim]LP: {lp}[/dim] — "
                f"mazo={deck_count}, mano={hand_count}, campo={field_count}"
            )
        self.console.print(Panel("\n".join(lines), title="Estado del Duelo", border_style="green"))

    def render_narration(self, line: NarrationLine) -> None:
        self.console.print(
            Panel(
                f"[bold yellow]{line.headline}[/bold yellow]\n[white]{line.body}[/white]",
                title=f"Narrador [{line.style}]",
                border_style="magenta",
            )
        )

    def select_tcg_interactive(self, input_func: Any = input) -> Any:
        """Muestra el selector inicial (1. Yu-Gi-Oh!, 2. Pokémon, 3. Magic) y devuelve el contexto cargado."""
        from card_tcg_ia.core.tcg_selector import format_tcg_info_panel, load_tcg_context, prompt_tcg_selection

        chosen = prompt_tcg_selection(input_func=input_func)
        ctx = load_tcg_context(chosen.tcg_id)
        if self.console is not None and Panel is not None:
            self.console.print(Panel(format_tcg_info_panel(chosen), title=chosen.full_name, expand=False))
        else:
            print(format_tcg_info_panel(chosen))
        return ctx