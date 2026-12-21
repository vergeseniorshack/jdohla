# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import pytest

from card_tcg_ia.narrative.avatar_catalog import (
    apply_avatar_customization,
    build_default_avatar,
    sync_avatar_unlocks_for_level,
)
from card_tcg_ia.narrative.characters_catalog import (
    CHARACTERS_BY_TCG,
    get_character_by_id,
    list_unlocked_characters_for_level,
    select_contextual_dialogue,
)

ALL_TRIGGERS = [
    "first_unlock",
    "lobby_greeting",
    "lobby_idle_poke",
    "rank_up_congrats",
    "match_start",
    "mirror_or_rival_intro",
    "first_damage_dealt",
    "critical_low_life",
    "signature_card_played",
    "turn_thinking_hint",
    "victory",
    "defeat",
    "concede_reaction",
]


def test_avatar_five_layers_default_and_level_locks() -> None:
    for tcg_id in ("duel_monsters", "magic", "pokemon"):
        avatar = build_default_avatar("user-1", tcg_id)  # type: ignore[arg-type]
        assert avatar.base_silhouette
        assert avatar.outfit_id
        assert avatar.frame_id
        assert avatar.companion_or_relic_id
        assert avatar.title_badge_id
        assert avatar.expression == "neutral"

    dm_avatar = build_default_avatar("user-1", "duel_monsters")
    # En Nivel 0 no puede equipar el manto de Nivel 30
    with pytest.raises(PermissionError):
        apply_avatar_customization(dm_avatar, outfit_id="out_dm_king_mantle")

    # Al subir a Nivel 30 se desbloquea y actualiza el marco al del Rey de los Duelos
    dm_lv30 = sync_avatar_unlocks_for_level(dm_avatar, 30)
    assert dm_lv30.frame_id == "frame_dm_king"
    customized = apply_avatar_customization(
        dm_lv30,
        outfit_id="out_dm_king_mantle",
        title_badge_id="ttl_dm_monarch",
        expression="confident",
    )
    assert customized.outfit_id == "out_dm_king_mantle"
    assert customized.title_badge_id == "ttl_dm_monarch"
    assert customized.expression == "confident"


def test_all_18_characters_unlock_schedule_and_13_dialogue_triggers() -> None:
    for tcg_id in ("duel_monsters", "magic", "pokemon"):
        chars = CHARACTERS_BY_TCG[tcg_id]
        assert len(chars) == 6
        assert [c.unlock_level for c in chars] == [0, 5, 10, 15, 20, 30]

        # En Nivel 0 solo está desbloqueado el Guía Inicial
        assert len(list_unlocked_characters_for_level(tcg_id, 0)) == 1
        # En Nivel 12 hay 3 personajes (niveles 0, 5 y 10)
        assert len(list_unlocked_characters_for_level(tcg_id, 12)) == 3
        # En Nivel 30 están los 6 completos
        assert len(list_unlocked_characters_for_level(tcg_id, 30)) == 6

        for char in chars:
            for trig in ALL_TRIGGERS:
                line = select_contextual_dialogue(
                    char,
                    trigger_type=trig,  # type: ignore[arg-type]
                    player_level=30,
                    interaction_index=1,
                )
                assert line.text.strip()

    # Verifica saludo evolutivo y rotación de pokes en Lobby
    aoi = get_character_by_id("duel_monsters", "dm_aoi_kazama")
    early_greet = select_contextual_dialogue(aoi, trigger_type="lobby_greeting", player_level=2)
    high_greet = select_contextual_dialogue(aoi, trigger_type="lobby_greeting", player_level=22)
    assert early_greet.text != high_greet.text

    poke_0 = select_contextual_dialogue(aoi, trigger_type="lobby_idle_poke", interaction_index=0)
    poke_1 = select_contextual_dialogue(aoi, trigger_type="lobby_idle_poke", interaction_index=1)
    assert poke_0.text != poke_1.text