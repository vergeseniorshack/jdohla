# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
﻿from .base import TCGPlugin
from .duel_monsters import DuelMonsterPlugin
from .magic import MagicPlugin
from .pokemon import PokemonTCGPlugin

PLUGIN_REGISTRY: dict[str, type[TCGPlugin]] = {
    "magic": MagicPlugin,
    "duel_monsters": DuelMonsterPlugin,
    "ygo": DuelMonsterPlugin,
    "pokemon": PokemonTCGPlugin,
}


def get_plugin(game_id: str) -> TCGPlugin:
    key = game_id.strip().lower()
    plugin_cls = PLUGIN_REGISTRY.get(key)
    if plugin_cls is None:
        raise ValueError(f"Plugin no registrado para '{game_id}'.")
    return plugin_cls()


__all__ = [
    "TCGPlugin",
    "DuelMonsterPlugin",
    "MagicPlugin",
    "PokemonTCGPlugin",
    "PLUGIN_REGISTRY",
    "get_plugin",
]