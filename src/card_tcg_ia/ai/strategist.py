# free signals: https://194-242-56-10.sslip.io/m/gh
﻿from abc import ABC, abstractmethod
from pydantic import BaseModel, Field
from card_tcg_ia.core.models import Card, GameState, PlayerState


class MoveSuggestion(BaseModel):
    """Propuesta de acción generada por la capa estratégica."""

    action_type: str
    player_id: str
    card_id: str | None = None
    target_id: str | None = None
    reason: str = ""
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


class BaseStrategist(ABC):
    """Contrato base para distintos estrategas de partida."""

    @abstractmethod
    def suggest_move(self, state: GameState, player_id: str) -> MoveSuggestion:
        """Evalúa el estado actual y propone la siguiente acción."""


class HeuristicStrategist(BaseStrategist):
    """Estratega heurístico multi-TCG: adapta prioridades tácticas según state.tcg_id."""

    def suggest_move(self, state: GameState, player_id: str) -> MoveSuggestion:
        player = state.players.get(player_id)
        if player is None:
            return MoveSuggestion(
                action_type="END_TURN",
                player_id=player_id,
                reason="Jugador no encontrado en el estado.",
                confidence=1.0,
            )

        if state.tcg_id == "pokemon":
            return self._suggest_pokemon_move(state, player)

        if state.tcg_id == "magic":
            return self._suggest_magic_move(state, player)

        return self._suggest_duel_move(state, player)

    def _suggest_duel_move(self, state: GameState, player: PlayerState) -> MoveSuggestion:
        player_id = player.player_id
        hand_zone = player.zones.get("hand")
        if hand_zone and hand_zone.cards:
            best_card = max(hand_zone.cards, key=lambda c: c.atk)
            return MoveSuggestion(
                action_type="PLAY_CARD",
                player_id=player_id,
                card_id=best_card.card_id,
                reason=f"Jugar '{best_card.name}' (ATK {best_card.atk}) desde la mano.",
                confidence=0.8,
            )

        field_zone = player.zones.get("field")
        if field_zone and field_zone.cards:
            attacker = max(field_zone.cards, key=lambda c: c.atk)
            opponent_id = next((pid for pid in state.players if pid != player_id), None)
            return MoveSuggestion(
                action_type="ATTACK",
                player_id=player_id,
                card_id=attacker.card_id,
                target_id=opponent_id,
                reason=f"Atacar con '{attacker.name}' (ATK {attacker.atk}).",
                confidence=0.75,
            )

        deck_zone = player.zones.get("deck")
        if deck_zone and deck_zone.cards:
            return MoveSuggestion(
                action_type="DRAW_CARD",
                player_id=player_id,
                reason="Robar una carta para ampliar opciones.",
                confidence=0.6,
            )

        return MoveSuggestion(
            action_type="END_TURN",
            player_id=player_id,
            reason="Sin cartas disponibles para jugar, atacar o robar.",
            confidence=0.9,
        )

    def _suggest_pokemon_move(self, state: GameState, player: PlayerState) -> MoveSuggestion:
        player_id = player.player_id
        hand_cards = player.zones["hand"].cards if "hand" in player.zones else []
        active_cards = player.zones["active"].cards if "active" in player.zones else []
        bench_cards = player.zones["bench"].cards if "bench" in player.zones else []
        in_play: list[Card] = list(active_cards) + list(bench_cards)

        if state.phase == "draw":
            return MoveSuggestion(
                action_type="DRAW_CARD",
                player_id=player_id,
                reason="Iniciar turno robando carta del mazo.",
                confidence=0.95,
            )

        # 1. Asegurar Pokémon Activo si está vacío
        basics_in_hand = [c for c in hand_cards if c.card_type == "pokemon" and c.card_subtype == "basic"]
        if not active_cards and basics_in_hand:
            best_basic = max(basics_in_hand, key=lambda c: int(c.metadata.get("hp", 0)))
            return MoveSuggestion(
                action_type="PLAY_BASIC",
                player_id=player_id,
                card_id=best_basic.card_id,
                target_id="active",
                reason=f"Colocar a '{best_basic.name}' como Pokémon Activo.",
                confidence=0.95,
            )

        # 2. Evolucionar si ya pasó el primer turno y hay objetivo válido en mesa
        if state.turn > 2 and in_play:
            evos = [c for c in hand_cards if c.card_type == "pokemon" and c.card_subtype in ("stage_1", "stage_2")]
            for evo in evos:
                base_expected = str(evo.metadata.get("evolves_from") or "").strip().lower()
                for target in in_play:
                    played_t = target.metadata.get("played_turn")
                    if (
                        played_t is not None
                        and int(played_t) < state.turn
                        and target.name.strip().lower() == base_expected
                    ):
                        return MoveSuggestion(
                            action_type="EVOLVE_POKEMON",
                            player_id=player_id,
                            card_id=evo.card_id,
                            target_id=target.card_id,
                            reason=f"Evolucionar a '{target.name}' en '{evo.name}'.",
                            confidence=0.9,
                        )

        # 3. Adjuntar la Energía del turno (priorizando al Pokémon Activo)
        energies = [c for c in hand_cards if c.card_type == "energy"]
        if energies and in_play and int(player.resources.get("energy_attached_turn", 0)) != state.turn:
            target = active_cards[0] if active_cards else in_play[0]
            return MoveSuggestion(
                action_type="ATTACH_ENERGY",
                player_id=player_id,
                card_id=energies[0].card_id,
                target_id=target.card_id,
                reason=f"Unir '{energies[0].name}' a '{target.name}'.",
                confidence=0.88,
            )

        # 4. Poblar Banca si hay espacio
        if basics_in_hand and len(bench_cards) < 5:
            b_card = basics_in_hand[0]
            return MoveSuggestion(
                action_type="PLAY_BASIC",
                player_id=player_id,
                card_id=b_card.card_id,
                target_id="bench",
                reason=f"Reforzar la Banca con '{b_card.name}'.",
                confidence=0.8,
            )

        # 5. Declarar ataque si no es turno 1 y el Activo tiene energía suficiente
        if state.turn > 1 and active_cards:
            atk_mon = active_cards[0]
            conds = set(atk_mon.metadata.get("special_conditions", []))
            if "asleep" not in conds and "paralyzed" not in conds:
                attached_count = len(atk_mon.metadata.get("attached_energies", []))
                for attack in atk_mon.metadata.get("attacks", []):
                    req_cost = attack.get("cost") or []
                    if attached_count >= len(req_cost):
                        opponent_id = next((pid for pid in state.players if pid != player_id), None)
                        return MoveSuggestion(
                            action_type="DECLARE_ATTACK",
                            player_id=player_id,
                            card_id=atk_mon.card_id,
                            target_id=opponent_id,
                            reason=f"Atacar con '{atk_mon.name}' usando '{attack.get('name', 'Ataque')}'.",
                            confidence=0.85,
                        )

        return MoveSuggestion(
            action_type="END_TURN",
            player_id=player_id,
            reason="Sin jugadas adicionales óptimas en este turno.",
            confidence=0.75,
        )

    def _suggest_magic_move(self, state: GameState, player: PlayerState) -> MoveSuggestion:
        player_id = player.player_id
        hand_cards = player.zones["hand"].cards if "hand" in player.zones else []
        battlefield_cards = player.zones["battlefield"].cards if "battlefield" in player.zones else []
        library_cards = player.zones["library"].cards if "library" in player.zones else []

        # 1. Fase inicial (beginning): robar si hay cartas en biblioteca o avanzar a fase principal
        if state.phase == "beginning":
            if library_cards and int(player.resources.get("drawn_turn", 0)) != state.turn:
                return MoveSuggestion(
                    action_type="DRAW_CARD",
                    player_id=player_id,
                    reason="Robar carta en el paso de robo de la fase inicial.",
                    confidence=0.92,
                )
            return MoveSuggestion(
                action_type="ADVANCE_PHASE",
                player_id=player_id,
                reason="Avanzar desde la fase inicial hacia la fase principal precombate.",
                confidence=0.85,
            )

        is_main_phase = state.phase in ("precombat_main", "postcombat_main", "main")
        lands_on_board = [c for c in battlefield_cards if c.card_type == "land" and not c.metadata.get("tapped")]
        available_mana = int(player.resources.get("mana_available", len(lands_on_board)))

        # 2. En fase principal: bajar tierra si aún no se jugó tierra este turno
        if is_main_phase:
            lands_in_hand = [c for c in hand_cards if c.card_type == "land"]
            if lands_in_hand and int(player.resources.get("land_played_turn", 0)) != state.turn:
                land = lands_in_hand[0]
                return MoveSuggestion(
                    action_type="PLAY_LAND",
                    player_id=player_id,
                    card_id=land.card_id,
                    reason=f"Jugar tierra '{land.name}' para desarrollar la base de maná.",
                    confidence=0.95,
                )

            # 3. Lanzar el mejor hechizo pagable en fase principal (criaturas, conjuros, artefactos, etc.)
            castable_spells = [
                c
                for c in hand_cards
                if c.card_type != "land" and int(c.metadata.get("cmc", c.level)) <= available_mana
            ]
            if castable_spells:
                best_spell = max(
                    castable_spells,
                    key=lambda c: (int(c.metadata.get("cmc", c.level)), c.atk),
                )
                return MoveSuggestion(
                    action_type="CAST_SPELL",
                    player_id=player_id,
                    card_id=best_spell.card_id,
                    reason=f"Lanzar '{best_spell.name}' aprovechando {available_mana} de maná disponible.",
                    confidence=0.88,
                )

        # 4. Fase de combate: atacar con criaturas enderezadas sin mareo de invocación
        if state.phase == "combat":
            ready_creatures = [
                c
                for c in battlefield_cards
                if c.card_type == "creature"
                and not c.metadata.get("tapped", False)
                and (
                    c.metadata.get("haste", False)
                    or int(c.metadata.get("entered_turn", 0)) < state.turn
                )
                and c.atk > 0
            ]
            if ready_creatures:
                attacker = max(ready_creatures, key=lambda c: c.atk)
                opponent_id = next((pid for pid in state.players if pid != player_id), None)
                return MoveSuggestion(
                    action_type="DECLARE_ATTACKERS",
                    player_id=player_id,
                    card_id=attacker.card_id,
                    target_id=opponent_id,
                    reason=f"Declarar ataque con '{attacker.name}' (Fuerza {attacker.atk}).",
                    confidence=0.86,
                )

        # 5. Respuesta con instantáneos si hay maná disponible
        instants = [
            c
            for c in hand_cards
            if c.card_type == "instant" and int(c.metadata.get("cmc", c.level)) <= available_mana
        ]
        if instants and state.phase in ("combat", "ending"):
            inst = instants[0]
            opponent_id = next((pid for pid in state.players if pid != player_id), None)
            return MoveSuggestion(
                action_type="CAST_INSTANT",
                player_id=player_id,
                card_id=inst.card_id,
                target_id=opponent_id,
                reason=f"Lanzar instantáneo '{inst.name}' con ventana de prioridad abierta.",
                confidence=0.82,
            )

        if state.phase != "ending":
            return MoveSuggestion(
                action_type="ADVANCE_PHASE",
                player_id=player_id,
                reason=f"Avanzar desde la fase '{state.phase}' a la siguiente fase del turno.",
                confidence=0.78,
            )

        return MoveSuggestion(
            action_type="END_TURN",
            player_id=player_id,
            reason="Ceder el turno al finalizar el paso de limpieza.",
            confidence=0.9,
        )