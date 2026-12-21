# free signals: https://194-242-56-10.sslip.io/m/gh
from rich.console import Console

from card_tcg_ia.core.tcg_selector import load_tcg_context, resolve_tcg_choice
from card_tcg_ia.main import _select_tcg_context
from card_tcg_ia.ui.cli import DuelCLI


def test_resolve_tcg_choice_menu_order_and_aliases() -> None:
    c1 = resolve_tcg_choice("1")
    c2 = resolve_tcg_choice("2")
    c3 = resolve_tcg_choice("3")

    assert c1 is not None and c1.tcg_id == "duel_monsters"
    assert c2 is not None and c2.tcg_id == "pokemon"
    assert c3 is not None and c3.tcg_id == "magic"
    assert resolve_tcg_choice("ygo") == c1
    assert resolve_tcg_choice("pokemon") == c2
    assert resolve_tcg_choice("mtg") == c3


def test_load_tcg_context_returns_plugin_and_metadata() -> None:
    for tcg_id in ("duel_monsters", "pokemon", "magic"):
        ctx = load_tcg_context(tcg_id)
        assert ctx["tcg_id"] == tcg_id
        assert ctx["plugin"] is not None
        assert "full_name" in ctx


def test_select_tcg_interactive_and_startup_helper() -> None:
    cli = DuelCLI(console=Console(record=True))
    inputs = iter(["invalida", "2"])
    ctx = cli.select_tcg_interactive(input_func=lambda _: next(inputs))
    assert ctx["tcg_id"] == "pokemon"

    startup_ctx = _select_tcg_context(cli, "3")
    assert startup_ctx["tcg_id"] == "magic"