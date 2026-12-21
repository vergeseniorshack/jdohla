# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from card_tcg_ia.narrative.avatar_catalog import AVATAR_COSMETICS_BY_TCG
from card_tcg_ia.narrative.characters_catalog import get_character_by_id
from card_tcg_ia.narrative.models import GATE_TOMES_BY_SOURCE_LEVEL
from card_tcg_ia.narrative.story_catalog import (
    get_missions_for_tcg,
    get_story_chapters_for_tcg,
    list_gate_missions_for_level,
)


def test_six_story_chapters_cover_levels_0_to_30_across_all_tcgs() -> None:
    for tcg_id in ("duel_monsters", "magic", "pokemon"):
        chapters = get_story_chapters_for_tcg(tcg_id)
        assert len(chapters) == 6
        assert chapters[0].min_level == 0
        assert chapters[-1].max_level == 30

        cosmetic_ids = {c.cosmetic_id for c in AVATAR_COSMETICS_BY_TCG[tcg_id]}
        for idx, ch in enumerate(chapters):
            assert ch.chapter_number == idx + 1
            # Valida que los personajes y el título cosmético existan en los catálogos
            assert get_character_by_id(tcg_id, ch.featured_character_id)
            assert get_character_by_id(tcg_id, ch.boss_character_id)
            assert ch.completion_title_badge_id in cosmetic_ids
            if idx > 0:
                assert ch.min_level == chapters[idx - 1].max_level + 1


def test_gate_missions_supply_exact_tomes_and_bo3_final_boss() -> None:
    for tcg_id in ("duel_monsters", "magic", "pokemon"):
        missions = get_missions_for_tcg(tcg_id)
        assert len(missions) == 18

        for gate_level, required_tomes in GATE_TOMES_BY_SOURCE_LEVEL.items():
            gate_missions = list_gate_missions_for_level(tcg_id, gate_level)
            assert len(gate_missions) == 1
            boss_mission = gate_missions[0]
            assert boss_mission.tomes_reward == required_tomes
            if gate_level == 29:
                # Ascenso final a Nivel 30 exige Bo3 contra el Soberano Mítico
                assert boss_mission.target_count == 3
            else:
                assert boss_mission.target_count == 1