# free signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from card_tcg_ia.narrative.models import (
    MAX_PLAYER_LEVEL,
    build_progress_view,
    resolve_rank_for_level,
    tomes_required_for_next_level,
    xp_required_for_next_level,
)


def test_xp_curve_from_level_0_to_max() -> None:
    # Nivel 0 -> 1: 100*(1^2) + 150*(1) = 250 XP
    assert xp_required_for_next_level(0) == 250
    # Nivel 4 -> 5: 100*(25) + 150*(5) = 3250 XP
    assert xp_required_for_next_level(4) == 3250
    # Nivel 29 -> 30: 100*(900) + 150*(30) = 94500 XP
    assert xp_required_for_next_level(29) == 94500
    # Nivel 30 (tope): 0 XP
    assert xp_required_for_next_level(MAX_PLAYER_LEVEL) == 0


def test_progress_bar_gate_lock_and_rank_up_states() -> None:
    # En Nivel 4 con XP llena pero sin Tomos o con misión pendiente -> XP_CAPPED_GATE_LOCKED
    locked = build_progress_view(
        user_id="u-1",
        tcg_id="duel_monsters",
        current_level=4,
        xp_in_current_level=5000,
        total_xp_earned=9000,
        tomes_balance=0,
        pending_gate_missions=["dm_m_ch1_boss"],
    )
    assert locked.xp_in_current_level == 3250
    assert locked.progress_percent == 100.0
    assert locked.tomes_required_for_next_level == 1
    assert locked.tomes_display_name == "Códices del Milenio"
    assert locked.status == "XP_CAPPED_GATE_LOCKED"

    # Al completar misión y tener el Tomo -> READY_FOR_RANK_UP
    ready = build_progress_view(
        user_id="u-1",
        tcg_id="duel_monsters",
        current_level=4,
        xp_in_current_level=3250,
        total_xp_earned=9000,
        tomes_balance=1,
        pending_gate_missions=[],
    )
    assert ready.status == "READY_FOR_RANK_UP"


def test_ranks_and_gate_tomes_across_all_three_tcgs() -> None:
    assert resolve_rank_for_level("duel_monsters", 0).display_name == "Duelista Novato"
    assert resolve_rank_for_level("duel_monsters", 30).display_name == "Rey de los Duelos"
    assert resolve_rank_for_level("magic", 30).display_name == "Planeswalker Mítico"
    assert resolve_rank_for_level("pokemon", 30).display_name == "Campeón Mundial"
    assert tomes_required_for_next_level(29) == 20