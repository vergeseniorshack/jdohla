# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from card_tcg_ia.narrative.models import DialogueTriggerType
from card_tcg_ia.narrative.service import NarrativeService


@dataclass
class NarrativeDuelBridge:
    """Conecta un EventBus de partida con NarrativeService para diálogos y misiones automáticas."""

    narrative_service: NarrativeService
    user_id: str
    tcg_id: str
    character_id: str | None = None
    rival_character_id: str | None = None
    low_life_threshold: float = 0.25
    on_dialogue: Callable[[dict[str, Any]], None] | None = None
    _first_damage_emitted: bool = field(default=False, init=False)
    _low_life_emitted: bool = field(default=False, init=False)
    _match_started_emitted: bool = field(default=False, init=False)

    def _resolve_character_id(self) -> str | None:
        if self.character_id:
            return self.character_id
        progress = self.narrative_service.get_progress(self.user_id, self.tcg_id)
        return progress.active_companion_character_id

    def _trigger(self, trigger_type: DialogueTriggerType) -> dict[str, Any] | None:
        char_id = self._resolve_character_id()
        if not char_id:
            return None
        try:
            result = self.narrative_service.interact_with_character(
                self.user_id,
                self.tcg_id,
                char_id,
                trigger_type=trigger_type,
                rival_character_id=self.rival_character_id if trigger_type == "mirror_or_rival_intro" else None,
            )
        except PermissionError:
            return None
        if self.on_dialogue is not None:
            self.on_dialogue(result)
        return result

    def handle_event(self, event: Any) -> None:
        event_type = (
            getattr(event, "event_type", None)
            or (event.get("event_type") if isinstance(event, dict) else "")
            or ""
        ).lower()
        payload = (
            getattr(event, "payload", None)
            or (event.get("payload") if isinstance(event, dict) else {})
            or {}
        )

        if event_type in {"duel_initialized", "match_start", "game_started"}:
            if not self._match_started_emitted:
                self._match_started_emitted = True
                if self.rival_character_id:
                    self._trigger("mirror_or_rival_intro")
                else:
                    self._trigger("match_start")
            return

        if event_type in {"card_played", "summon_performed", "spell_cast"}:
            self.narrative_service.record_mission_event(
                self.user_id, self.tcg_id, event_key="cards_played", increment=1
            )
            if payload.get("is_signature") or payload.get("rarity") in {"mythic", "boss", "ace"}:
                self._trigger("signature_card_played")
            return

        if event_type in {"chain_resolved", "stack_resolved", "response_triggered"}:
            self.narrative_service.record_mission_event(
                self.user_id,
                self.tcg_id,
                event_key="chain_or_response_resolved",
                increment=1,
            )
            return

        if event_type in {"damage_dealt", "attack_resolved", "lp_changed"}:
            attacker_id = str(payload.get("attacker_id") or payload.get("source_player_id") or "")
            if attacker_id == self.user_id and not self._first_damage_emitted:
                self._first_damage_emitted = True
                self._trigger("first_damage_dealt")

            target_id = str(payload.get("target_player_id") or payload.get("player_id") or "")
            hp = payload.get("hp")
            max_hp = payload.get("max_hp")
            if (
                target_id == self.user_id
                and not self._low_life_emitted
                and isinstance(hp, (int, float))
                and isinstance(max_hp, (int, float))
                and max_hp > 0
                and (hp / max_hp) <= self.low_life_threshold
            ):
                self._low_life_emitted = True
                self._trigger("critical_low_life")
            return

        if event_type in {"turn_thinking_hint", "ai_hint_requested"}:
            self._trigger("turn_thinking_hint")
            return

        if event_type in {"duel_conceded", "concede"}:
            self.narrative_service.record_mission_event(
                self.user_id, self.tcg_id, event_key="duel_completed", increment=1
            )
            self._trigger("concede_reaction")
            return

        if event_type in {"duel_ended", "match_end", "victory", "defeat"}:
            self.narrative_service.record_mission_event(
                self.user_id, self.tcg_id, event_key="duel_completed", increment=1
            )
            winner_id = payload.get("winner_player_id")
            if event_type == "victory" or winner_id == self.user_id:
                self._trigger("victory")
                boss_id = payload.get("boss_character_id") or self.rival_character_id
                if boss_id:
                    self.narrative_service.record_mission_event(
                        self.user_id,
                        self.tcg_id,
                        event_key=f"boss_defeated:{boss_id}",
                        increment=1,
                    )
            else:
                self._trigger("defeat")

    def attach(self, event_bus: Any) -> None:
        """Suscribe el puente al EventBus si expone `subscribe` o `on`."""
        if hasattr(event_bus, "subscribe") and callable(event_bus.subscribe):
            event_bus.subscribe("*", self.handle_event)
        elif hasattr(event_bus, "on") and callable(event_bus.on):
            for name in (
                "duel_initialized",
                "match_start",
                "card_played",
                "chain_resolved",
                "damage_dealt",
                "duel_conceded",
                "duel_ended",
            ):
                try:
                    event_bus.on(name, self.handle_event)
                except Exception:
                    pass