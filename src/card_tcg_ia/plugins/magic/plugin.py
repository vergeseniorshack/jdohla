# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from card_tcg_ia.core.events import EventBus, GameEvent
from card_tcg_ia.core.models import Card, GameState, PlayerState, Zone
from card_tcg_ia.plugins.base import TCGPlugin


MANA_COLORS: tuple[str, ...] = ("W", "U", "B", "R", "G", "C")
MAGIC_COLORS: frozenset[str] = frozenset({"W", "U", "B", "R", "G"})

MAGIC_PHASES: tuple[str, ...] = (
    "beginning",
    "precombat_main",
    "combat",
    "postcombat_main",
    "ending",
)

MAGIC_STEPS_BY_PHASE: dict[str, tuple[str, ...]] = {
    "beginning": ("untap", "upkeep", "draw"),
    "precombat_main": ("main",),
    "combat": (
        "beginning_of_combat",
        "declare_attackers",
        "declare_blockers",
        "combat_damage",
        "end_of_combat",
    ),
    "postcombat_main": ("main",),
    "ending": ("end_step", "cleanup"),
}


@dataclass
class StackItem:
    item_id: str
    controller_id: str
    source_card_id: str | None
    kind: str
    name: str
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass
class CombatResolutionResult:
    attacker_ids: list[str]
    blockers_by_attacker: dict[str, list[str]]
    damage_to_defenders: dict[str, int]
    destroyed_card_ids: list[str]
    life_gained: dict[str, int]


class MagicPlugin(TCGPlugin):
    game_id: str = "magic"

    def __init__(self) -> None:
        self.mana_pools: dict[str, dict[str, int]] = {}
        self.lands_played_this_turn: dict[str, int] = {}
        self.max_lands_per_turn: dict[str, int] = {}
        self.current_step: str = "untap"
        self.priority_player_id: str | None = None
        self.passed_priority: set[str] = set()
        self.stack: list[StackItem] = []
        self.attackers: list[str] = []
        self.blockers: dict[str, list[str]] = {}

    def format_label(self, key: str = "game") -> str:
        labels = {
            "game": "Magic: The Gathering",
            "life": "Vidas",
            "mana": "Maná",
            "library": "Biblioteca",
            "deck": "Biblioteca",
            "hand": "Mano",
            "battlefield": "Campo de batalla",
            "graveyard": "Cementerio",
            "exile": "Exilio",
            "stack": "Pila",
            "command": "Zona de mando",
        }
        return labels.get(key.strip().lower(), key)

    def create_initial_state(
        self,
        player_names: list[str] | None = None,
        starting_life: int = 20,
        event_bus: EventBus | None = None,
        **kwargs: Any,
    ) -> GameState:
        names = player_names or ["Player 1", "Player 2"]
        players: dict[str, PlayerState] = {}
        for idx, name in enumerate(names):
            pid = f"p{idx + 1}"
            players[pid] = PlayerState(
                player_id=pid,
                name=name,
                resources={"life": starting_life},
            )
        state = GameState(
            game_id=self.game_id,
            tcg_id=self.game_id,
            turn=1,
            phase="beginning",
            active_player_id="p1",
            players=players,
        )
        return self.setup_game(state, event_bus=event_bus)

    def _publish_event(
        self,
        event_bus: EventBus | None,
        event_type: str,
        payload: dict[str, Any],
    ) -> None:
        if event_bus is None:
            return
        try:
            event = GameEvent(event_type=event_type, payload=payload)
        except TypeError:
            event = GameEvent(event_type=event_type, data=payload)
        event_bus.publish(event)

    def _ensure_player_state(self, player_id: str) -> None:
        if player_id not in self.mana_pools:
            self.mana_pools[player_id] = {color: 0 for color in MANA_COLORS}
        if player_id not in self.lands_played_this_turn:
            self.lands_played_this_turn[player_id] = 0
        if player_id not in self.max_lands_per_turn:
            self.max_lands_per_turn[player_id] = 1

    def _clear_combat(self) -> None:
        self.attackers.clear()
        self.blockers.clear()

    def setup_game(self, state: GameState, event_bus: EventBus | None = None) -> GameState:
        state.phase = "beginning"
        self.current_step = "untap"
        self.stack.clear()
        self.passed_priority.clear()
        self._clear_combat()

        for player in state.players.values():
            player.resources.setdefault("life", 20)
            self._ensure_player_state(player.player_id)
            for zone_name in (
                "library",
                "hand",
                "battlefield",
                "graveyard",
                "exile",
                "stack",
                "command",
            ):
                if zone_name not in player.zones:
                    player.zones[zone_name] = Zone(name=zone_name, cards=[])

        player_ids = list(state.players.keys())
        if state.active_player_id in state.players:
            self.priority_player_id = state.active_player_id
        elif player_ids:
            state.active_player_id = player_ids[0]
            self.priority_player_id = player_ids[0]

        self._publish_event(
            event_bus,
            "magic_game_initialized",
            {
                "phase": state.phase,
                "step": self.current_step,
                "active_player_id": self.priority_player_id,
            },
        )
        return state

    def empty_mana_pool(self, player_id: str) -> None:
        self._ensure_player_state(player_id)
        for color in MANA_COLORS:
            self.mana_pools[player_id][color] = 0

    def add_mana(
        self,
        player_id: str,
        mana: dict[str, int],
        event_bus: EventBus | None = None,
    ) -> dict[str, int]:
        self._ensure_player_state(player_id)
        for color, amount in mana.items():
            if color in self.mana_pools[player_id] and amount > 0:
                self.mana_pools[player_id][color] += int(amount)

        self._publish_event(
            event_bus,
            "magic_mana_added",
            {"player_id": player_id, "mana": mana},
        )
        return dict(self.mana_pools[player_id])

    def can_play_land(self, player_id: str, phase: str) -> bool:
        self._ensure_player_state(player_id)
        is_main_phase = phase in ("precombat_main", "postcombat_main")
        stack_empty = len(self.stack) == 0
        under_limit = (
            self.lands_played_this_turn[player_id] < self.max_lands_per_turn[player_id]
        )
        return is_main_phase and stack_empty and under_limit

    # --- Prioridad y Pila ---

    def pass_priority(
        self,
        state: GameState,
        player_id: str,
        event_bus: EventBus | None = None,
    ) -> StackItem | None:
        """Registra el pase de prioridad de player_id; si todos pasan, resuelve el tope de la pila."""
        self.passed_priority.add(player_id)
        player_ids = list(state.players.keys())

        if len(player_ids) > 1:
            curr = player_id if player_id in player_ids else (self.priority_player_id or player_ids[0])
            next_idx = (player_ids.index(curr) + 1) % len(player_ids)
            self.priority_player_id = player_ids[next_idx]

        all_passed = bool(player_ids) and all(pid in self.passed_priority for pid in player_ids)
        self._publish_event(
            event_bus,
            "magic_priority_passed",
            {
                "player_id": player_id,
                "next_priority_player_id": self.priority_player_id,
                "all_passed": all_passed,
                "stack_depth": len(self.stack),
            },
        )

        if all_passed:
            self.passed_priority.clear()
            if self.stack:
                return self.resolve_top_stack_item(event_bus=event_bus, state=state)
        return None

    def _cleanup_zero_toughness_creatures(
        self,
        state: GameState,
        event_bus: EventBus | None = None,
    ) -> list[str]:
        """Envía al cementerio criaturas en campo cuya resistencia efectiva sea menor o igual a 0."""
        destroyed_ids: list[str] = []
        for player in state.players.values():
            bf = player.zones.get("battlefield")
            gy = player.zones.get("graveyard")
            if not bf:
                continue
            survivors: list[Card] = []
            for card in bf.cards:
                if card.card_type == "creature":
                    raw_toughness = (
                        int(card.metadata["toughness"])
                        if "toughness" in card.metadata
                        else int(card.defense)
                    )
                    if raw_toughness <= 0:
                        destroyed_ids.append(card.card_id)
                        if gy is not None:
                            gy.cards.append(card)
                        continue
                survivors.append(card)
            bf.cards = survivors

        if destroyed_ids:
            self._publish_event(
                event_bus,
                "magic_creatures_destroyed",
                {"destroyed_card_ids": destroyed_ids},
            )
        return destroyed_ids

    def push_to_stack(
        self,
        item: StackItem,
        event_bus: EventBus | None = None,
    ) -> int:
        self.stack.append(item)
        self.passed_priority.clear()
        self.priority_player_id = item.controller_id
        self._publish_event(
            event_bus,
            "magic_stack_pushed",
            {
                "item_id": item.item_id,
                "controller_id": item.controller_id,
                "kind": item.kind,
                "name": item.name,
                "stack_depth": len(self.stack),
            },
        )
        return len(self.stack)

    def resolve_top_stack_item(
        self,
        event_bus: EventBus | None = None,
        state: GameState | None = None,
    ) -> StackItem | None:
        if not self.stack:
            return None
        resolved = self.stack.pop()
        self.passed_priority.clear()

        if state is not None and isinstance(resolved.payload, dict):
            effect = str(resolved.payload.get("effect", "")).lower()
            amount = int(resolved.payload.get("amount", 0))
            if effect == "damage" and amount > 0:
                target_pid = resolved.payload.get("target_player_id")
                if not target_pid:
                    target_pid = next(
                        (pid for pid in state.players if pid != resolved.controller_id),
                        None,
                    )
                if target_pid in state.players:
                    cur_life = int(state.players[target_pid].resources.get("life", 20))
                    state.players[target_pid].resources["life"] = cur_life - amount
            elif effect == "draw" and amount > 0:
                ctrl_player = state.players.get(resolved.controller_id)
                if ctrl_player is not None:
                    lib = ctrl_player.zones.get("library")
                    hand = ctrl_player.zones.get("hand")
                    if lib is not None and hand is not None:
                        for _ in range(amount):
                            if not lib.cards:
                                ctrl_player.resources["deck_out"] = 1
                                break
                            hand.cards.append(lib.cards.pop(0))

        self._publish_event(
            event_bus,
            "magic_stack_resolved",
            {
                "item_id": resolved.item_id,
                "controller_id": resolved.controller_id,
                "kind": resolved.kind,
                "name": resolved.name,
                "remaining_stack": len(self.stack),
            },
        )
        return resolved

    # --- Combate (Atacantes, Bloqueadores y Daño) ---

    @staticmethod
    def _card_keywords(card: Card) -> set[str]:
        raw = card.metadata.get("keywords") or []
        return {str(k).strip().lower() for k in raw if str(k).strip()}

    @staticmethod
    def _card_toughness(card: Card) -> int:
        if "toughness" in card.metadata:
            return int(card.metadata["toughness"])
        return max(1, int(card.defense))

    def _find_card_in_battlefield(
        self, state: GameState, card_id: str
    ) -> tuple[PlayerState, Card] | None:
        for player in state.players.values():
            bf = player.zones.get("battlefield")
            if not bf:
                continue
            for card in bf.cards:
                if card.card_id == card_id:
                    return player, card
        return None

    def can_creature_attack(self, card: Card, turn: int) -> bool:
        if card.card_type != "creature":
            return False
        if bool(card.metadata.get("tapped", False)):
            return False
        if bool(card.metadata.get("cant_attack", False)):
            return False
        keywords = self._card_keywords(card)
        has_haste = "haste" in keywords or bool(card.metadata.get("haste", False))
        entered_turn = int(card.metadata.get("entered_turn", 0))
        if not has_haste and entered_turn >= turn:
            return False
        return int(card.atk) > 0

    def declare_attackers(
        self,
        state: GameState,
        attacker_ids: list[str],
        event_bus: EventBus | None = None,
    ) -> list[str]:
        valid_ids: list[str] = []
        for cid in attacker_ids:
            found = self._find_card_in_battlefield(state, cid)
            if not found:
                continue
            _, card = found
            if not self.can_creature_attack(card, state.turn):
                continue
            keywords = self._card_keywords(card)
            if "vigilance" not in keywords and not bool(card.metadata.get("vigilance", False)):
                card.metadata["tapped"] = True
            valid_ids.append(cid)

        self.attackers = valid_ids
        self.blockers = {cid: [] for cid in valid_ids}
        self.current_step = "declare_attackers"
        self.passed_priority.clear()

        self._publish_event(
            event_bus,
            "magic_attackers_declared",
            {
                "active_player_id": state.active_player_id,
                "attacker_ids": list(self.attackers),
            },
        )
        return list(self.attackers)

    def can_block_attacker(self, blocker: Card, attacker: Card) -> bool:
        if blocker.card_type != "creature":
            return False
        if bool(blocker.metadata.get("tapped", False)):
            return False
        if bool(blocker.metadata.get("cant_block", False)):
            return False
        atk_kw = self._card_keywords(attacker)
        blk_kw = self._card_keywords(blocker)
        if "flying" in atk_kw and ("flying" not in blk_kw and "reach" not in blk_kw):
            return False
        return True

    def declare_blockers(
        self,
        state: GameState,
        assignments: dict[str, list[str]],
        event_bus: EventBus | None = None,
    ) -> dict[str, list[str]]:
        used_blockers: set[str] = set()
        result: dict[str, list[str]] = {aid: [] for aid in self.attackers}

        for attacker_id, blocker_ids in assignments.items():
            if attacker_id not in result:
                continue
            atk_found = self._find_card_in_battlefield(state, attacker_id)
            if not atk_found:
                continue
            _, atk_card = atk_found
            for bid in blocker_ids:
                if bid in used_blockers:
                    continue
                blk_found = self._find_card_in_battlefield(state, bid)
                if not blk_found:
                    continue
                _, blk_card = blk_found
                if self.can_block_attacker(blk_card, atk_card):
                    result[attacker_id].append(bid)
                    used_blockers.add(bid)

        self.blockers = result
        self.current_step = "declare_blockers"
        self.passed_priority.clear()

        self._publish_event(
            event_bus,
            "magic_blockers_declared",
            {
                "blockers": {k: list(v) for k, v in self.blockers.items()},
            },
        )
        return {k: list(v) for k, v in self.blockers.items()}

    def resolve_combat_damage(
        self,
        state: GameState,
        defender_id: str | None = None,
        event_bus: EventBus | None = None,
    ) -> CombatResolutionResult:
        self.current_step = "combat_damage"
        player_ids = list(state.players.keys())
        target_defender_id = defender_id or next(
            (pid for pid in player_ids if pid != state.active_player_id),
            player_ids[0] if player_ids else "p2",
        )
        defender_player = state.players.get(target_defender_id)

        damage_to_defenders: dict[str, int] = {}
        life_gained: dict[str, int] = {}
        marked_damage: dict[str, int] = {}

        for attacker_id in self.attackers:
            atk_found = self._find_card_in_battlefield(state, attacker_id)
            if not atk_found:
                continue
            atk_player, atk_card = atk_found
            atk_power = max(0, int(atk_card.atk))
            atk_kw = self._card_keywords(atk_card)
            assigned_blockers = self.blockers.get(attacker_id, [])

            if not assigned_blockers:
                if defender_player is not None and atk_power > 0:
                    cur_life = int(defender_player.resources.get("life", 20))
                    defender_player.resources["life"] = cur_life - atk_power
                    damage_to_defenders[target_defender_id] = (
                        damage_to_defenders.get(target_defender_id, 0) + atk_power
                    )
                    if "lifelink" in atk_kw:
                        atk_player.resources["life"] = (
                            int(atk_player.resources.get("life", 20)) + atk_power
                        )
                        life_gained[atk_player.player_id] = (
                            life_gained.get(atk_player.player_id, 0) + atk_power
                        )
            else:
                remaining_power = atk_power
                for bid in assigned_blockers:
                    blk_found = self._find_card_in_battlefield(state, bid)
                    if not blk_found:
                        continue
                    _, blk_card = blk_found
                    toughness = self._card_toughness(blk_card)
                    needed = max(0, toughness - marked_damage.get(bid, 0))
                    dealt = needed if "trample" in atk_kw else min(remaining_power, needed)
                    if dealt > 0:
                        marked_damage[bid] = marked_damage.get(bid, 0) + dealt
                        if "deathtouch" in atk_kw:
                            marked_damage[bid] = max(marked_damage[bid], toughness)
                        if "lifelink" in atk_kw:
                            atk_player.resources["life"] = (
                                int(atk_player.resources.get("life", 20)) + dealt
                            )
                            life_gained[atk_player.player_id] = (
                                life_gained.get(atk_player.player_id, 0) + dealt
                            )
                        remaining_power = max(0, remaining_power - dealt)

                if "trample" in atk_kw and remaining_power > 0 and defender_player is not None:
                    cur_life = int(defender_player.resources.get("life", 20))
                    defender_player.resources["life"] = cur_life - remaining_power
                    damage_to_defenders[target_defender_id] = (
                        damage_to_defenders.get(target_defender_id, 0) + remaining_power
                    )
                    if "lifelink" in atk_kw:
                        atk_player.resources["life"] = (
                            int(atk_player.resources.get("life", 20)) + remaining_power
                        )
                        life_gained[atk_player.player_id] = (
                            life_gained.get(atk_player.player_id, 0) + remaining_power
                        )

                # Daño de vuelta de los bloqueadores hacia el atacante
                for bid in assigned_blockers:
                    blk_found = self._find_card_in_battlefield(state, bid)
                    if not blk_found:
                        continue
                    blk_player, blk_card = blk_found
                    blk_power = max(0, int(blk_card.atk))
                    if blk_power <= 0:
                        continue
                    blk_kw = self._card_keywords(blk_card)
                    marked_damage[attacker_id] = marked_damage.get(attacker_id, 0) + blk_power
                    if "deathtouch" in blk_kw:
                        marked_damage[attacker_id] = max(
                            marked_damage[attacker_id], self._card_toughness(atk_card)
                        )
                    if "lifelink" in blk_kw:
                        blk_player.resources["life"] = (
                            int(blk_player.resources.get("life", 20)) + blk_power
                        )
                        life_gained[blk_player.player_id] = (
                            life_gained.get(blk_player.player_id, 0) + blk_power
                        )

        # Mover criaturas con daño letal al cementerio
        destroyed_ids: list[str] = []
        for player in state.players.values():
            bf = player.zones.get("battlefield")
            gy = player.zones.get("graveyard")
            if not bf:
                continue
            survivors: list[Card] = []
            for card in bf.cards:
                dmg = marked_damage.get(card.card_id, 0)
                toughness = self._card_toughness(card)
                if dmg >= toughness and toughness > 0:
                    destroyed_ids.append(card.card_id)
                    if gy is not None:
                        gy.cards.append(card)
                else:
                    survivors.append(card)
            bf.cards = survivors

        res = CombatResolutionResult(
            attacker_ids=list(self.attackers),
            blockers_by_attacker={k: list(v) for k, v in self.blockers.items()},
            damage_to_defenders=damage_to_defenders,
            destroyed_card_ids=destroyed_ids,
            life_gained=life_gained,
        )
        self._clear_combat()

        self._publish_event(
            event_bus,
            "magic_combat_resolved",
            {
                "attacker_ids": res.attacker_ids,
                "damage_to_defenders": res.damage_to_defenders,
                "destroyed_card_ids": res.destroyed_card_ids,
                "life_gained": res.life_gained,
            },
        )
        return res

    # --- Fases y Turnos ---

    def advance_phase(self, state: GameState, event_bus: EventBus | None = None) -> GameState:
        current = state.phase if state.phase in MAGIC_PHASES else "beginning"
        idx = MAGIC_PHASES.index(current)

        for player_id in state.players:
            self.empty_mana_pool(player_id)

        self.passed_priority.clear()
        if current == "combat":
            self._clear_combat()

        player_ids = list(state.players.keys())

        if idx + 1 < len(MAGIC_PHASES):
            state.phase = MAGIC_PHASES[idx + 1]
            self.current_step = MAGIC_STEPS_BY_PHASE[state.phase][0]
        else:
            state.turn += 1
            if player_ids:
                curr_idx = (
                    player_ids.index(state.active_player_id)
                    if state.active_player_id in player_ids
                    else 0
                )
                next_idx = (curr_idx + 1) % len(player_ids)
                state.active_player_id = player_ids[next_idx]
            state.phase = "beginning"
            self.current_step = "untap"
            for player in state.players.values():
                self.lands_played_this_turn[player.player_id] = 0
                self.max_lands_per_turn[player.player_id] = 1
                bf = player.zones.get("battlefield")
                if bf:
                    for card in bf.cards:
                        card.metadata["tapped"] = False

        self.priority_player_id = state.active_player_id or (player_ids[0] if player_ids else None)

        self._publish_event(
            event_bus,
            "magic_phase_advanced",
            {
                "turn": state.turn,
                "phase": state.phase,
                "step": self.current_step,
                "active_player_id": self.priority_player_id,
            },
        )
        return state

    def next_phase(self, state: GameState, event_bus: EventBus | None = None) -> GameState:
        return self.advance_phase(state, event_bus=event_bus)

    def check_victory(self, state: GameState) -> PlayerState | None:
        players = list(state.players.values())
        if len(players) <= 1:
            return None

        losers: set[str] = set()
        for p in players:
            if int(p.resources.get("life", 20)) <= 0 or int(p.resources.get("deck_out", 0)) > 0:
                losers.add(p.player_id)
            elif (
                state.phase == "beginning"
                and self.current_step == "draw"
                and state.active_player_id == p.player_id
            ):
                lib = p.zones.get("library")
                if lib is not None and len(lib.cards) == 0:
                    losers.add(p.player_id)

        alive_players = [p for p in players if p.player_id not in losers]
        if len(alive_players) == 1:
            return alive_players[0]
        return None

    def can_pay_mana(self, player_id: str, cost: dict[str, int]) -> bool:
        self._ensure_player_state(player_id)
        pool = dict(self.mana_pools[player_id])
        generic_needed = 0

        for symbol, raw_amount in cost.items():
            amount = max(0, int(raw_amount))
            if amount == 0:
                continue
            key = symbol.strip().upper()
            if key in MAGIC_COLORS or key == "C":
                available = pool.get(key, 0)
                if available < amount:
                    return False
                pool[key] = available - amount
            else:
                generic_needed += amount

        return sum(pool.values()) >= generic_needed

    def pay_mana(
        self,
        player_id: str,
        cost: dict[str, int],
        event_bus: EventBus | None = None,
    ) -> bool:
        if not self.can_pay_mana(player_id, cost):
            return False

        self._ensure_player_state(player_id)
        pool = self.mana_pools[player_id]
        generic_needed = 0

        for symbol, raw_amount in cost.items():
            amount = max(0, int(raw_amount))
            if amount == 0:
                continue
            key = symbol.strip().upper()
            if key in MAGIC_COLORS or key == "C":
                pool[key] -= amount
            else:
                generic_needed += amount

        for color in ("C", "G", "R", "U", "B", "W"):
            if generic_needed <= 0:
                break
            take = min(pool.get(color, 0), generic_needed)
            pool[color] -= take
            generic_needed -= take

        self._publish_event(
            event_bus,
            "magic_mana_paid",
            {"player_id": player_id, "cost": dict(cost), "remaining_pool": dict(pool)},
        )
        return True

    def play_land(
        self,
        state: GameState,
        player_id: str,
        card_id: str,
        event_bus: EventBus | None = None,
    ) -> bool:
        if not self.can_play_land(player_id, state.phase):
            return False
        player = state.players.get(player_id)
        if player is None:
            return False
        hand = player.zones.get("hand")
        battlefield = player.zones.get("battlefield")
        if hand is None or battlefield is None:
            return False

        card = next((c for c in hand.cards if c.card_id == card_id), None)
        if card is None or card.card_type.lower() != "land":
            return False

        hand.cards.remove(card)
        card.metadata["tapped"] = False
        card.metadata["entered_turn"] = state.turn
        battlefield.cards.append(card)
        self.lands_played_this_turn[player_id] = self.lands_played_this_turn.get(player_id, 0) + 1

        self._publish_event(
            event_bus,
            "magic_land_played",
            {
                "player_id": player_id,
                "card_id": card.card_id,
                "card_name": card.name,
                "turn": state.turn,
            },
        )
        return True