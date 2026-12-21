from __future__ import annotations

from card_tcg_ia.narrative.duel_bridge import NarrativeDuelBridge
from card_tcg_ia.narrative.service import NarrativeService


def test_event_bus_bridge_triggers_dialogues_affinity_and_missions() -> None:
    svc = NarrativeService()
    dialogues: list[dict] = []

    bridge = NarrativeDuelBridge(
        narrative_service=svc,
        user_id="player-bridge-1",
        tcg_id="duel_monsters",
        rival_character_id="dm_renji_kuroda",
        on_dialogue=dialogues.append,
    )

    bridge.handle_event({"event_type": "match_start", "payload": {}})
    bridge.handle_event({"event_type": "damage_dealt", "payload": {"attacker_id": "player-bridge-1"}})
    bridge.handle_event(
        {
            "event_type": "damage_dealt",
            "payload": {"target_player_id": "player-bridge-1", "hp": 1000, "max_hp": 8000},
        }
    )
    bridge.handle_event({"event_type": "duel_ended", "payload": {"winner_player_id": "player-bridge-1"}})

    triggers = [d["trigger_type"] for d in dialogues]
    assert triggers == [
        "mirror_or_rival_intro",
        "first_damage_dealt",
        "critical_low_life",
        "victory",
    ]

    chars = svc.list_characters_status("player-bridge-1", "duel_monsters")["characters"]
    aoi = next(c for c in chars if c["character_id"] == "dm_aoi_kazama")
    assert aoi["interactions_count"] == 4
    assert aoi["affinity_points"] == 20

    story = svc.get_story_and_missions("player-bridge-1", "duel_monsters")
    op1 = next(m for m in story["chapters"][0]["missions"] if m["mission_id"] == "dm_m_ch1_op1")
    assert op1["current_count"] == 1