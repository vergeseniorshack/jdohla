# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
﻿from typing import Any

from card_tcg_ia.core.events import EventBus, GameEvent
from card_tcg_ia.core.models import Card, GameState, PlayerState, Zone
from card_tcg_ia.plugins.base import TCGPlugin
from card_tcg_ia.plugins.pokemon.catalog import (
    DeckValidationResult,
    PokemonCatalogClient,
    is_card_legal_in_format,
    validate_pokemon_deck,
)
from card_tcg_ia.plugins.pokemon.trainers_and_mechanics import (
    TRAINER_SUBTYPES,
    apply_special_condition,
    clear_all_stadiums,
    effective_attack_bonus,
    effective_max_hp,
    effective_retreat_cost,
    get_active_stadium,
    resolve_trainer_effect,
    toss_coin,
)

POKEMON_TYPES = {
    "grass",
    "fire",
    "water",
    "lightning",
    "psychic",
    "fighting",
    "darkness",
    "metal",
    "dragon",
    "colorless",
}

SPECIAL_CONDITIONS = {"poisoned", "burned", "asleep", "paralyzed", "confused"}


class PokemonTCGPlugin(TCGPlugin):
    """Perfil estándar de Pokémon TCG: zonas, preparación, energías, evolución, entrenadores, habilidades y combate."""

    tcg_id = "pokemon"
    display_name = "Pokémon TCG"

    _PHASES = ["draw", "main", "attack", "end"]
    _LABELS = {
        "prizes_remaining": "Premios Restantes",
        "deck": "Mazo",
        "hand": "Mano",
        "active": "Pokémon Activo",
        "bench": "Banca",
        "prizes": "Cartas de Premio",
        "discard": "Pila de Descartes",
        "stadium": "Estadio",
        "lost_zone": "Zona Perdida",
        "draw": "Fase de Robo",
        "main": "Fase Principal",
        "attack": "Fase de Ataque",
        "end": "Chequeo Pokémon",
    }

    def __init__(
        self,
        event_bus: EventBus | None = None,
        bench_limit: int = 5,
        prize_count: int = 6,
    ) -> None:
        self.event_bus = event_bus
        self.bench_limit = bench_limit
        self.prize_count = prize_count

    def _emit(
        self,
        event_bus: EventBus | None,
        event_type: str,
        actor_id: str | None,
        payload: dict[str, Any],
    ) -> None:
        bus = event_bus or self.event_bus
        if bus is not None:
            bus.publish(GameEvent(event_type=event_type, actor_id=actor_id, payload=payload))

    def _build_zones(self) -> dict[str, Zone]:
        return {
            "deck": Zone(name="deck", cards=[]),
            "hand": Zone(name="hand", cards=[]),
            "active": Zone(name="active", cards=[]),
            "bench": Zone(name="bench", cards=[]),
            "prizes": Zone(name="prizes", cards=[]),
            "discard": Zone(name="discard", cards=[]),
            "stadium": Zone(name="stadium", cards=[]),
            "lost_zone": Zone(name="lost_zone", cards=[]),
        }

    def create_initial_state(
        self,
        game_id: str,
        p1_name: str = "Entrenador 1",
        p2_name: str = "Rival IA",
    ) -> GameState:
        def _base_resources() -> dict[str, int | float]:
            return {
                "prizes_remaining": self.prize_count,
                "energy_attached_turn": 0,
                "retreated_turn": 0,
                "supporter_played_turn": 0,
                "stadium_played_turn": 0,
                "mulligans": 0,
            }

        p1 = PlayerState(
            player_id="p1",
            name=p1_name,
            resources=_base_resources(),
            zones=self._build_zones(),
        )
        p2 = PlayerState(
            player_id="p2",
            name=p2_name,
            resources=_base_resources(),
            zones=self._build_zones(),
        )
        return GameState(
            game_id=game_id,
            tcg_id=self.tcg_id,
            turn=1,
            phase="draw",
            active_player_id="p1",
            players={"p1": p1, "p2": p2},
        )

    def next_phase(self, current_phase: str) -> str:
        if current_phase not in self._PHASES:
            return self._PHASES[0]
        idx = self._PHASES.index(current_phase)
        return self._PHASES[(idx + 1) % len(self._PHASES)]

    def format_label(self, key: str) -> str:
        return self._LABELS.get(key, key)

    # -------------------------------------------------------------------------
    # Constructores de cartas Pokémon, Energía y Entrenador
    # -------------------------------------------------------------------------
    @staticmethod
    def make_pokemon_card(
        card_id: str,
        name: str,
        hp: int,
        pokemon_type: str = "colorless",
        stage: str = "basic",
        evolves_from: str | None = None,
        attacks: list[dict[str, Any]] | None = None,
        abilities: list[dict[str, Any]] | None = None,
        weakness: str | None = None,
        resistance: str | None = None,
        retreat_cost: int = 1,
        prize_value: int = 1,
        rule_box: str | None = None,
    ) -> Card:
        ptype = pokemon_type.lower() if pokemon_type.lower() in POKEMON_TYPES else "colorless"
        return Card(
            card_id=card_id,
            name=name,
            card_type="pokemon",
            card_subtype=stage.lower(),
            metadata={
                "hp": int(hp),
                "damage": 0,
                "pokemon_type": ptype,
                "evolves_from": evolves_from,
                "attacks": list(attacks or []),
                "abilities": list(abilities or []),
                "weakness": weakness.lower() if weakness else None,
                "resistance": resistance.lower() if resistance else None,
                "retreat_cost": max(0, int(retreat_cost)),
                "prize_value": max(1, min(3, int(prize_value))),
                "rule_box": rule_box,
                "attached_energies": [],
                "attached_tool": None,
                "special_conditions": [],
                "played_turn": None,
                "ability_used_turn": 0,
            },
        )

    @staticmethod
    def make_basic_energy(card_id: str, energy_type: str, name: str | None = None) -> Card:
        etype = energy_type.lower() if energy_type.lower() in POKEMON_TYPES else "colorless"
        return Card(
            card_id=card_id,
            name=name or f"Energía {etype.capitalize()}",
            card_type="energy",
            card_subtype="basic",
            metadata={"energy_type": etype},
        )

    @staticmethod
    def make_trainer_card(
        card_id: str,
        name: str,
        trainer_subtype: str = "item",
        effect: str = "none",
        amount: int = 0,
        **extra_metadata: Any,
    ) -> Card:
        subtype = trainer_subtype.lower()
        if subtype not in TRAINER_SUBTYPES:
            raise ValueError(f"Subtipo de Entrenador inválido: {trainer_subtype}")
        meta: dict[str, Any] = {"effect": effect, "amount": int(amount)}
        meta.update(extra_metadata)
        return Card(
            card_id=card_id,
            name=name,
            card_type="trainer",
            card_subtype=subtype,
            metadata=meta,
        )

    def has_basic_pokemon_in_hand(self, player: PlayerState) -> bool:
        hand = player.zones.get("hand")
        if hand is None:
            return False
        return any(c.card_type == "pokemon" and c.card_subtype == "basic" for c in hand.cards)

    # -------------------------------------------------------------------------
    # Preparación (Setup): mano de 7, mulligan y 6 premios
    # -------------------------------------------------------------------------
    def draw_opening_hand_and_prizes(
        self,
        state: GameState,
        player_id: str,
        hand_size: int = 7,
        event_bus: EventBus | None = None,
    ) -> bool:
        player = state.players.get(player_id)
        if player is None:
            return False
        deck = player.zones["deck"]
        hand = player.zones["hand"]
        prizes = player.zones["prizes"]

        if len(deck.cards) < hand_size:
            return False

        for _ in range(hand_size):
            hand.cards.append(deck.cards.pop(0))

        if not self.has_basic_pokemon_in_hand(player):
            player.resources["mulligans"] = int(player.resources.get("mulligans", 0)) + 1
            deck.cards.extend(hand.cards)
            hand.cards.clear()
            self._emit(
                event_bus,
                "MULLIGAN_DECLARED",
                player_id,
                {"mulligans": player.resources["mulligans"]},
            )
            return False

        to_prize = min(self.prize_count, len(deck.cards))
        for _ in range(to_prize):
            prizes.cards.append(deck.cards.pop(0))
        player.resources["prizes_remaining"] = len(prizes.cards)

        self._emit(
            event_bus,
            "OPENING_SETUP_READY",
            player_id,
            {"hand_count": len(hand.cards), "prizes_count": len(prizes.cards)},
        )
        return True

    def start_turn_draw(
        self,
        state: GameState,
        player_id: str,
        event_bus: EventBus | None = None,
    ) -> str | None:
        player = state.players.get(player_id)
        if player is None:
            return None
        deck = player.zones["deck"]
        if not deck.cards:
            player.resources["deck_out"] = 1
            winner_id = next((pid for pid in state.players if pid != player_id), None)
            self._emit(
                event_bus,
                "GAME_OVER",
                winner_id,
                {"winner_id": winner_id, "loser_id": player_id, "reason": "deck_out"},
            )
            return None

        drawn = deck.cards.pop(0)
        player.zones["hand"].cards.append(drawn)
        state.phase = "main"
        self._emit(
            event_bus,
            "CARD_DRAWN",
            player_id,
            {"card_id": drawn.card_id, "card_name": drawn.name, "turn": state.turn},
        )
        return drawn.card_id

    # -------------------------------------------------------------------------
    # Acciones de Fase Principal: Básicos, Evolución, Energía, Entrenadores, Habilidades y Retirada
    # -------------------------------------------------------------------------
    def play_basic_pokemon(
        self,
        state: GameState,
        player_id: str,
        card_id: str,
        to_zone: str | None = None,
        event_bus: EventBus | None = None,
    ) -> bool:
        if state.phase != "main":
            return False
        player = state.players.get(player_id)
        if player is None:
            return False
        hand = player.zones["hand"]
        active = player.zones["active"]
        bench = player.zones["bench"]

        idx = next((i for i, c in enumerate(hand.cards) if c.card_id == card_id), None)
        if idx is None:
            return False

        card = hand.cards[idx]
        if card.card_type != "pokemon" or card.card_subtype != "basic":
            return False

        target_zone_name = to_zone or ("active" if not active.cards else "bench")
        if target_zone_name == "active":
            if len(active.cards) >= 1:
                return False
            dest_zone = active
        elif target_zone_name == "bench":
            if len(bench.cards) >= self.bench_limit:
                return False
            dest_zone = bench
        else:
            return False

        hand.cards.pop(idx)
        card.metadata["played_turn"] = state.turn
        dest_zone.cards.append(card)

        self._emit(
            event_bus,
            "POKEMON_PLAYED",
            player_id,
            {"card_id": card.card_id, "card_name": card.name, "to_zone": target_zone_name},
        )
        return True

    def attach_energy(
        self,
        state: GameState,
        player_id: str,
        energy_card_id: str,
        target_pokemon_id: str,
        event_bus: EventBus | None = None,
    ) -> bool:
        if state.phase != "main" or state.active_player_id != player_id:
            return False
        player = state.players.get(player_id)
        if player is None:
            return False
        if int(player.resources.get("energy_attached_turn", 0)) == state.turn:
            return False

        hand = player.zones["hand"]
        e_idx = next((i for i, c in enumerate(hand.cards) if c.card_id == energy_card_id), None)
        if e_idx is None or hand.cards[e_idx].card_type != "energy":
            return False

        target_pokemon = self._find_in_play_pokemon(player, target_pokemon_id)
        if target_pokemon is None:
            return False

        energy_card = hand.cards.pop(e_idx)
        attached: list[dict[str, Any]] = target_pokemon.metadata.setdefault("attached_energies", [])
        attached.append(energy_card.model_dump())
        player.resources["energy_attached_turn"] = state.turn

        self._emit(
            event_bus,
            "ENERGY_ATTACHED",
            player_id,
            {
                "energy_id": energy_card.card_id,
                "energy_type": energy_card.metadata.get("energy_type", "colorless"),
                "target_pokemon_id": target_pokemon.card_id,
                "target_pokemon_name": target_pokemon.name,
            },
        )
        return True

    def play_trainer(
        self,
        state: GameState,
        player_id: str,
        trainer_card_id: str,
        target_pokemon_id: str | None = None,
        target_player_id: str | None = None,
        event_bus: EventBus | None = None,
    ) -> bool:
        """Juega una carta de Entrenador (item, supporter, stadium o tool) respetando límites oficiales."""
        if state.phase != "main" or state.active_player_id != player_id:
            return False
        player = state.players.get(player_id)
        if player is None:
            return False
        hand = player.zones["hand"]

        idx = next((i for i, c in enumerate(hand.cards) if c.card_id == trainer_card_id), None)
        if idx is None:
            return False
        card = hand.cards[idx]
        if card.card_type != "trainer":
            return False

        subtype = (card.card_subtype or "item").lower()
        if subtype not in TRAINER_SUBTYPES:
            return False

        if subtype == "supporter":
            if state.turn == 1:
                return False
            if int(player.resources.get("supporter_played_turn", 0)) == state.turn:
                return False

        if subtype == "stadium":
            if int(player.resources.get("stadium_played_turn", 0)) == state.turn:
                return False
            current_stadium = get_active_stadium(state)
            if (
                current_stadium is not None
                and current_stadium.name.strip().lower() == card.name.strip().lower()
            ):
                return False

            hand.cards.pop(idx)
            clear_all_stadiums(state)
            player.zones["stadium"].cards.append(card)
            player.resources["stadium_played_turn"] = state.turn
            self._emit(
                event_bus,
                "TRAINER_PLAYED",
                player_id,
                {"card_id": card.card_id, "card_name": card.name, "subtype": "stadium"},
            )
            return True

        if subtype == "tool":
            if not target_pokemon_id:
                return False
            target_mon = self._find_in_play_pokemon(player, target_pokemon_id)
            if target_mon is None or target_mon.metadata.get("attached_tool") is not None:
                return False

            hand.cards.pop(idx)
            target_mon.metadata["attached_tool"] = card.model_dump()
            self._emit(
                event_bus,
                "TOOL_ATTACHED",
                player_id,
                {
                    "tool_id": card.card_id,
                    "tool_name": card.name,
                    "target_pokemon_id": target_mon.card_id,
                    "target_pokemon_name": target_mon.name,
                },
            )
            return True

        rival_id = target_player_id or next((pid for pid in state.players if pid != player_id), "")
        rival = state.players.get(rival_id)
        played_card = hand.cards.pop(idx)
        outcome = resolve_trainer_effect(
            state=state,
            player=player,
            card=played_card,
            target_pokemon_id=target_pokemon_id,
            rival_player=rival,
        )
        if outcome is None:
            hand.cards.insert(idx, played_card)
            return False

        player.zones["discard"].cards.append(played_card)
        if subtype == "supporter":
            player.resources["supporter_played_turn"] = state.turn

        self._emit(
            event_bus,
            "TRAINER_PLAYED",
            player_id,
            {
                "card_id": played_card.card_id,
                "card_name": played_card.name,
                "subtype": subtype,
                "outcome": outcome,
            },
        )
        return True

    def use_ability(
        self,
        state: GameState,
        player_id: str,
        pokemon_id: str,
        ability_index: int = 0,
        event_bus: EventBus | None = None,
    ) -> bool:
        """Activa una Habilidad de un Pokémon en juego (1 vez por turno por instancia)."""
        if state.phase != "main" or state.active_player_id != player_id:
            return False
        player = state.players.get(player_id)
        if player is None:
            return False
        mon = self._find_in_play_pokemon(player, pokemon_id)
        if mon is None:
            return False
        if int(mon.metadata.get("ability_used_turn", 0)) == state.turn:
            return False

        abilities: list[dict[str, Any]] = mon.metadata.get("abilities", [])
        if ability_index < 0 or ability_index >= len(abilities):
            return False

        ability = abilities[ability_index]
        effect = str(ability.get("effect", "none")).lower()
        amount = int(ability.get("amount", 0))

        if effect == "draw":
            deck = player.zones["deck"]
            for _ in range(max(0, amount)):
                if not deck.cards:
                    break
                player.zones["hand"].cards.append(deck.cards.pop(0))
        elif effect == "heal_self":
            mon.metadata["damage"] = max(0, int(mon.metadata.get("damage", 0)) - max(0, amount))

        mon.metadata["ability_used_turn"] = state.turn
        self._emit(
            event_bus,
            "ABILITY_USED",
            player_id,
            {
                "pokemon_id": mon.card_id,
                "pokemon_name": mon.name,
                "ability_name": ability.get("name", "Habilidad"),
                "effect": effect,
            },
        )
        return True

    def evolve_pokemon(
        self,
        state: GameState,
        player_id: str,
        evolution_card_id: str,
        target_pokemon_id: str,
        event_bus: EventBus | None = None,
    ) -> bool:
        if state.phase != "main" or state.active_player_id != player_id:
            return False
        if state.turn <= 2:
            return False

        player = state.players.get(player_id)
        if player is None:
            return False

        hand = player.zones["hand"]
        evo_idx = next((i for i, c in enumerate(hand.cards) if c.card_id == evolution_card_id), None)
        if evo_idx is None:
            return False

        evo_card = hand.cards[evo_idx]
        if evo_card.card_type != "pokemon" or evo_card.card_subtype not in ("stage_1", "stage_2"):
            return False

        zone_name, target_idx, base_pokemon = self._locate_in_play_pokemon(player, target_pokemon_id)
        if base_pokemon is None or zone_name is None or target_idx is None:
            return False

        played_turn = base_pokemon.metadata.get("played_turn")
        if played_turn is None or int(played_turn) >= state.turn:
            return False

        expected_base = (evo_card.metadata.get("evolves_from") or "").strip().lower()
        if expected_base != base_pokemon.name.strip().lower():
            return False

        hand.cards.pop(evo_idx)
        evo_card.metadata["damage"] = int(base_pokemon.metadata.get("damage", 0))
        evo_card.metadata["attached_energies"] = list(
            base_pokemon.metadata.get("attached_energies", [])
        )
        evo_card.metadata["attached_tool"] = base_pokemon.metadata.get("attached_tool")
        prev_stack = list(base_pokemon.metadata.get("evolution_stack", []))
        base_copy = base_pokemon.model_dump()
        base_copy["metadata"]["attached_energies"] = []
        base_copy["metadata"]["attached_tool"] = None
        prev_stack.append(base_copy)
        evo_card.metadata["evolution_stack"] = prev_stack
        evo_card.metadata["special_conditions"] = []
        evo_card.metadata["played_turn"] = state.turn

        player.zones[zone_name].cards[target_idx] = evo_card

        self._emit(
            event_bus,
            "POKEMON_EVOLVED",
            player_id,
            {
                "from_pokemon": base_pokemon.name,
                "to_pokemon": evo_card.name,
                "card_id": evo_card.card_id,
                "zone": zone_name,
            },
        )
        return True

    def retreat_active(
        self,
        state: GameState,
        player_id: str,
        bench_pokemon_id: str,
        event_bus: EventBus | None = None,
    ) -> bool:
        if state.phase != "main" or state.active_player_id != player_id:
            return False
        player = state.players.get(player_id)
        if player is None:
            return False
        if int(player.resources.get("retreated_turn", 0)) == state.turn:
            return False

        active_zone = player.zones["active"]
        bench_zone = player.zones["bench"]
        discard_zone = player.zones["discard"]
        if not active_zone.cards or not bench_zone.cards:
            return False

        active_mon = active_zone.cards[0]
        conditions = set(active_mon.metadata.get("special_conditions", []))
        if "asleep" in conditions or "paralyzed" in conditions:
            return False

        b_idx = next((i for i, c in enumerate(bench_zone.cards) if c.card_id == bench_pokemon_id), None)
        if b_idx is None:
            return False

        cost = effective_retreat_cost(active_mon)
        attached: list[dict[str, Any]] = list(active_mon.metadata.get("attached_energies", []))
        if len(attached) < cost:
            return False

        paid = attached[:cost]
        active_mon.metadata["attached_energies"] = attached[cost:]
        for e_data in paid:
            discard_zone.cards.append(Card(**e_data))

        active_mon.metadata["special_conditions"] = []
        promoted = bench_zone.cards.pop(b_idx)
        active_zone.cards[0] = promoted
        bench_zone.cards.append(active_mon)
        player.resources["retreated_turn"] = state.turn

        self._emit(
            event_bus,
            "POKEMON_RETREATED",
            player_id,
            {
                "retreated_pokemon": active_mon.name,
                "new_active_pokemon": promoted.name,
                "energy_paid": cost,
            },
        )
        return True

    # -------------------------------------------------------------------------
    # Combate, Condiciones Especiales, KO y Premios Múltiples (Rule Box)
    # -------------------------------------------------------------------------
    def has_sufficient_energy(self, pokemon: Card, cost: list[str]) -> bool:
        attached = [
            str(e.get("metadata", {}).get("energy_type", "colorless")).lower()
            for e in pokemon.metadata.get("attached_energies", [])
        ]
        pool = list(attached)
        colorless_needed = 0

        for req in cost:
            req_type = req.lower()
            if req_type == "colorless":
                colorless_needed += 1
            else:
                if req_type in pool:
                    pool.remove(req_type)
                else:
                    return False

        return len(pool) >= colorless_needed

    def declare_attack(
        self,
        state: GameState,
        attacker_player_id: str,
        defender_player_id: str,
        attack_index: int = 0,
        coin_flip: bool | None = None,
        event_bus: EventBus | None = None,
        preferred_bench_id: str | None = None,
    ) -> int:
        if state.active_player_id != attacker_player_id:
            return 0
        if state.phase not in ("main", "attack"):
            return 0
        if state.turn == 1:
            return 0

        attacker_player = state.players.get(attacker_player_id)
        defender_player = state.players.get(defender_player_id)
        if attacker_player is None or defender_player is None:
            return 0

        if not attacker_player.zones["active"].cards or not defender_player.zones["active"].cards:
            return 0

        atk_mon = attacker_player.zones["active"].cards[0]
        def_mon = defender_player.zones["active"].cards[0]

        conditions = set(atk_mon.metadata.get("special_conditions", []))
        if "asleep" in conditions or "paralyzed" in conditions:
            return 0

        attacks: list[dict[str, Any]] = atk_mon.metadata.get("attacks", [])
        if attack_index < 0 or attack_index >= len(attacks):
            return 0

        attack_info = attacks[attack_index]
        cost = list(attack_info.get("cost", []))
        if not self.has_sufficient_energy(atk_mon, cost):
            return 0

        state.phase = "attack"

        if "confused" in conditions:
            heads = toss_coin(coin_flip)
            if not heads:
                atk_mon.metadata["damage"] = int(atk_mon.metadata.get("damage", 0)) + 30
                self._emit(
                    event_bus,
                    "CONFUSION_SELF_DAMAGE",
                    attacker_player_id,
                    {"pokemon": atk_mon.name, "damage": 30},
                )
                self._check_knockout(
                    state,
                    attacker_player_id,
                    defender_player_id,
                    event_bus=event_bus,
                    preferred_bench_id=preferred_bench_id,
                )
                return 0

        base_damage = max(0, int(attack_info.get("damage", 0)))
        if base_damage > 0:
            base_damage += effective_attack_bonus(atk_mon, state)

        atk_type = str(atk_mon.metadata.get("pokemon_type", "colorless")).lower()
        def_weakness = def_mon.metadata.get("weakness")
        def_resistance = def_mon.metadata.get("resistance")

        final_damage = base_damage
        if final_damage > 0:
            if def_weakness and str(def_weakness).lower() == atk_type:
                final_damage *= 2
            if def_resistance and str(def_resistance).lower() == atk_type:
                final_damage = max(0, final_damage - 30)

        inflict_condition = attack_info.get("inflict_condition")
        if inflict_condition and str(inflict_condition).lower() in SPECIAL_CONDITIONS:
            apply_special_condition(def_mon, str(inflict_condition).lower(), state.turn)

        def_mon.metadata["damage"] = int(def_mon.metadata.get("damage", 0)) + final_damage

        self._emit(
            event_bus,
            "POKEMON_ATTACKED",
            attacker_player_id,
            {
                "attacker": atk_mon.name,
                "attack_name": attack_info.get("name", "Ataque"),
                "defender": def_mon.name,
                "damage": final_damage,
                "total_damage_on_defender": def_mon.metadata["damage"],
            },
        )

        self._check_knockout(
            state,
            defender_player_id,
            attacker_player_id,
            event_bus=event_bus,
            preferred_bench_id=preferred_bench_id,
        )
        return final_damage

    def apply_pokemon_checkup(
        self,
        state: GameState,
        coin_flip: bool | None = None,
        event_bus: EventBus | None = None,
        preferred_bench_id: str | None = None,
    ) -> None:
        """Chequeo Pokémon entre turnos: Veneno, Quemadura (+moneda), Dormido (+moneda) y Parálisis."""
        ending_player_id = state.active_player_id
        state.phase = "end"
        player_ids = list(state.players.keys())

        for pid in player_ids:
            player = state.players[pid]
            if not player.zones["active"].cards:
                continue
            active_mon = player.zones["active"].cards[0]
            conds = set(active_mon.metadata.get("special_conditions", []))
            if not conds:
                continue

            extra_dmg = 0
            if "poisoned" in conds:
                extra_dmg += 10
            if "burned" in conds:
                extra_dmg += 20
                if toss_coin(coin_flip):
                    conds.discard("burned")

            if "asleep" in conds and toss_coin(coin_flip):
                conds.discard("asleep")

            if "paralyzed" in conds and pid == ending_player_id:
                paralyzed_turn = int(active_mon.metadata.get("paralyzed_turn", state.turn))
                if state.turn > paralyzed_turn:
                    conds.discard("paralyzed")

            active_mon.metadata["special_conditions"] = sorted(conds)

            if extra_dmg > 0:
                active_mon.metadata["damage"] = int(active_mon.metadata.get("damage", 0)) + extra_dmg
                self._emit(
                    event_bus,
                    "SPECIAL_CONDITION_DAMAGE",
                    pid,
                    {
                        "pokemon": active_mon.name,
                        "damage": extra_dmg,
                        "remaining_conditions": sorted(conds),
                    },
                )
                rival_id = next((other for other in player_ids if other != pid), pid)
                self._check_knockout(
                    state,
                    pid,
                    rival_id,
                    event_bus=event_bus,
                    preferred_bench_id=preferred_bench_id,
                )

    def check_victory(self, state: GameState) -> tuple[PlayerState | None, str | None]:
        """Evalúa victoria por premios agotados, rival sin Pokémon o deck out en robo."""
        player_ids = list(state.players.keys())
        has_any_prizes_in_zones = any(
            len(state.players[pid].zones["prizes"].cards) > 0
            for pid in player_ids
            if state.players[pid].zones.get("prizes") is not None
        )

        if has_any_prizes_in_zones:
            for pid in player_ids:
                player = state.players[pid]
                prizes_zone = player.zones.get("prizes")
                remaining_prizes = (
                    len(prizes_zone.cards)
                    if prizes_zone is not None
                    else int(player.resources.get("prizes_remaining", self.prize_count))
                )
                if remaining_prizes == 0:
                    return player, "all_prizes_taken"

        for pid in player_ids:
            rival = state.players[pid]
            active_cards = rival.zones.get("active").cards if rival.zones.get("active") else []
            bench_cards = rival.zones.get("bench").cards if rival.zones.get("bench") else []
            if not active_cards and not bench_cards:
                winner_id = next((other for other in player_ids if other != pid), None)
                if winner_id:
                    return state.players[winner_id], "no_pokemon_in_play"

        for pid in player_ids:
            player = state.players[pid]
            deck_zone = player.zones.get("deck")
            deck_empty = deck_zone is not None and len(deck_zone.cards) == 0
            out_flag = int(player.resources.get("deck_out", 0)) > 0
            if out_flag or (
                state.turn > 1
                and state.phase == "draw"
                and state.active_player_id == pid
                and deck_empty
            ):
                winner_id = next((other for other in player_ids if other != pid), None)
                if winner_id:
                    return state.players[winner_id], "deck_out"

        return None, None

    def advance_turn(
        self,
        state: GameState,
        coin_flip: bool | None = None,
        event_bus: EventBus | None = None,
    ) -> GameState:
        """Ejecuta el chequeo entre turnos y pasa al siguiente jugador incrementando el turno."""
        self.apply_pokemon_checkup(state=state, coin_flip=coin_flip, event_bus=event_bus)
        player_ids = list(state.players.keys())
        if player_ids:
            curr_idx = (
                player_ids.index(state.active_player_id)
                if state.active_player_id in player_ids
                else 0
            )
            next_idx = (curr_idx + 1) % len(player_ids)
            state.active_player_id = player_ids[next_idx]
        state.turn += 1
        state.phase = "draw"
        self._emit(
            event_bus,
            "TURN_STARTED",
            state.active_player_id,
            {"turn": state.turn, "active_player_id": state.active_player_id, "phase": state.phase},
        )
        return state

    # -------------------------------------------------------------------------
    # Soporte interno: búsqueda, KO, descarte de herramientas y premios múltiples
    # -------------------------------------------------------------------------
    def _locate_in_play_pokemon(
        self, player: PlayerState, pokemon_id: str
    ) -> tuple[str | None, int | None, Card | None]:
        for zname in ("active", "bench"):
            zone = player.zones.get(zname)
            if zone is None:
                continue
            for idx, card in enumerate(zone.cards):
                if card.card_id == pokemon_id:
                    return zname, idx, card
        return None, None, None

    def _find_in_play_pokemon(self, player: PlayerState, pokemon_id: str) -> Card | None:
        _, _, card = self._locate_in_play_pokemon(player, pokemon_id)
        return card

    def _check_knockout(
        self,
        state: GameState,
        owner_id: str,
        credited_attacker_id: str,
        event_bus: EventBus | None = None,
        preferred_bench_id: str | None = None,
    ) -> bool:
        owner = state.players[owner_id]
        attacker = state.players[credited_attacker_id]
        active_zone = owner.zones["active"]
        if not active_zone.cards:
            return False

        mon = active_zone.cards[0]
        max_hp = effective_max_hp(mon)
        dmg = int(mon.metadata.get("damage", 0))
        if dmg < max_hp:
            return False

        prize_value = max(1, int(mon.metadata.get("prize_value", 1)))
        knocked_out = active_zone.cards.pop(0)
        discard = owner.zones["discard"]

        for e_data in knocked_out.metadata.pop("attached_energies", []):
            discard.cards.append(Card(**e_data))
        tool_data = knocked_out.metadata.pop("attached_tool", None)
        if isinstance(tool_data, dict):
            discard.cards.append(Card(**tool_data))
        for prev_data in knocked_out.metadata.pop("evolution_stack", []):
            discard.cards.append(Card(**prev_data))

        knocked_out.metadata["damage"] = 0
        knocked_out.metadata["special_conditions"] = []
        discard.cards.append(knocked_out)

        self._emit(
            event_bus,
            "POKEMON_KNOCKED_OUT",
            credited_attacker_id,
            {
                "owner_id": owner_id,
                "pokemon_id": knocked_out.card_id,
                "pokemon_name": knocked_out.name,
                "prize_value": prize_value,
            },
        )

        prizes_zone = attacker.zones["prizes"]
        taken_count = min(prize_value, len(prizes_zone.cards))
        for _ in range(taken_count):
            attacker.zones["hand"].cards.append(prizes_zone.cards.pop(0))
        attacker.resources["prizes_remaining"] = len(prizes_zone.cards)

        self._emit(
            event_bus,
            "PRIZE_TAKEN",
            credited_attacker_id,
            {
                "prizes_taken": taken_count,
                "prizes_remaining": attacker.resources["prizes_remaining"],
            },
        )

        if owner.zones["bench"].cards:
            promo_idx = 0
            if preferred_bench_id:
                found_idx = next(
                    (
                        i
                        for i, c in enumerate(owner.zones["bench"].cards)
                        if c.card_id == preferred_bench_id
                    ),
                    None,
                )
                if found_idx is not None:
                    promo_idx = found_idx
            promoted = owner.zones["bench"].cards.pop(promo_idx)
            active_zone.cards.append(promoted)

        if attacker.resources["prizes_remaining"] <= 0:
            self._emit(
                event_bus,
                "GAME_OVER",
                credited_attacker_id,
                {"winner_id": credited_attacker_id, "loser_id": owner_id, "reason": "all_prizes_taken"},
            )
        elif not active_zone.cards and not owner.zones["bench"].cards:
            self._emit(
                event_bus,
                "GAME_OVER",
                credited_attacker_id,
                {"winner_id": credited_attacker_id, "loser_id": owner_id, "reason": "no_pokemon_in_play"},
            )
        return True


__all__ = [
    "DeckValidationResult",
    "PokemonCatalogClient",
    "PokemonTCGPlugin",
    "is_card_legal_in_format",
    "validate_pokemon_deck",
]