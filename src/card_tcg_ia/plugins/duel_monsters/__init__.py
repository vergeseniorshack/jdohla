# free signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from typing import Any

from card_tcg_ia.core.events import EventBus, GameEvent
from card_tcg_ia.core.models import Card, GameState, PlayerState, Zone
from card_tcg_ia.plugins.advanced_mechanics import AdvancedDuelMechanics
from card_tcg_ia.plugins.base import TCGPlugin
from card_tcg_ia.plugins.card_effects import CardEffectRegistry
from card_tcg_ia.plugins.chain_engine import ChainResolver

SPELL_SUBTYPES = {"normal", "continuous", "equip", "quick_play", "ritual", "field"}
TRAP_SUBTYPES = {"normal", "continuous", "counter"}
EGYPTIAN_GODS = {"slifer", "ra", "obelisk"}


def _spell_speed_for_card(card: Card, subtype: str) -> int:
    if "spell_speed" in card.metadata:
        try:
            speed = int(card.metadata["spell_speed"])
            if speed in (1, 2, 3):
                return speed
        except (TypeError, ValueError):
            pass
    if card.card_type == "trap":
        return 3 if subtype == "counter" else 2
    if card.card_type == "spell" and subtype == "quick_play":
        return 2
    return 1


class DuelMonsterPlugin(TCGPlugin):
    """Perfil de Yu-Gi-Oh! con zonas, invocaciones, Mágicas/Trampas, Tokens y Dioses Egipcios."""

    tcg_id = "duel_monsters"
    display_name = "Duelo de Monstruos"

    _PHASES = ["draw", "standby", "main_1", "battle", "main_2", "end"]
    _LABELS = {
        "lp": "Puntos de Vida",
        "deck": "Deck Principal",
        "extra_deck": "Deck Extra",
        "hand": "Mano",
        "field": "Zona de Monstruos",
        "spell_trap_zone": "Zona de Magias y Trampas",
        "field_spell": "Zona de Campo",
        "graveyard": "Cementerio",
        "banished": "Destierro",
        "draw": "Fase de Robo",
        "standby": "Fase de Espera",
        "main_1": "Fase Principal 1",
        "battle": "Fase de Batalla",
        "main_2": "Fase Principal 2",
        "end": "Fase Final",
    }

    def __init__(self, event_bus: EventBus | None = None) -> None:
        self.event_bus = event_bus
        self.chains = ChainResolver(event_bus=event_bus)
        self.effects = CardEffectRegistry()
        self.advanced = AdvancedDuelMechanics()

    def resolve_chain(
        self,
        state: GameState,
        event_bus: EventBus | None = None,
    ) -> list[dict[str, Any]]:
        """Resuelve la cadena actual en orden LIFO (último en entrar, primero en resolverse)."""
        bus = event_bus or self.event_bus
        links: list[Any] = []

        if hasattr(self, "chains") and self.chains is not None:
            for attr_name in ("links", "chain", "stack", "items"):
                raw = getattr(self.chains, attr_name, None)
                if isinstance(raw, list):
                    links = list(raw)
                    raw.clear()
                    break

        resolved_entries: list[dict[str, Any]] = []
        for link in reversed(links):
            if isinstance(link, dict):
                if link.get("negated"):
                    continue
                resolved_entries.append(dict(link))
            else:
                if getattr(link, "negated", False):
                    continue
                resolved_entries.append(
                    {
                        "chain_link": getattr(link, "link_index", None),
                        "card_id": getattr(link, "source_id", getattr(link, "card_id", None)),
                        "card_name": getattr(link, "source_name", getattr(link, "card_name", None)),
                        "player_id": getattr(link, "player_id", None),
                        "spell_speed": getattr(link, "spell_speed", None),
                    }
                )

        if bus is not None:
            bus.publish(
                GameEvent(
                    event_type="CHAIN_RESOLVED",
                    actor_id=state.active_player_id,
                    payload={"resolved_count": len(resolved_entries), "links": resolved_entries},
                )
            )
        return resolved_entries

    def _build_zones(self) -> dict[str, Zone]:
        return {
            "deck": Zone(name="deck", cards=[]),
            "extra_deck": Zone(name="extra_deck", cards=[]),
            "hand": Zone(name="hand", cards=[]),
            "field": Zone(name="field", cards=[]),
            "spell_trap_zone": Zone(name="spell_trap_zone", cards=[]),
            "field_spell": Zone(name="field_spell", cards=[]),
            "graveyard": Zone(name="graveyard", cards=[]),
            "banished": Zone(name="banished", cards=[]),
        }

    def create_initial_state(
        self,
        game_id: str,
        p1_name: str = "Jugador 1",
        p2_name: str = "Rival IA",
    ) -> GameState:
        p1 = PlayerState(
            player_id="p1",
            name=p1_name,
            resources={"lp": 8000},
            zones=self._build_zones(),
        )
        p2 = PlayerState(
            player_id="p2",
            name=p2_name,
            resources={"lp": 8000},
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

    def _is_token(self, card: Card) -> bool:
        return card.card_type.lower() == "token" or bool(card.metadata.get("is_token"))

    def _send_card_to_graveyard_or_vanish(self, player: PlayerState, card: Card) -> None:
        """Las fichas (Token) nunca van al cementerio; desaparecen al dejar el campo."""
        if self._is_token(card):
            return
        graveyard = player.zones.get("graveyard")
        if graveyard is not None:
            graveyard.cards.append(card)

    def create_token(
        self,
        state: GameState,
        player_id: str,
        token_id: str,
        name: str = "Ficha",
        atk: int = 0,
        defense: int = 0,
        level: int = 1,
        position: str = "ATK",
        event_bus: EventBus | None = None,
    ) -> bool:
        """Crea una carta de tipo Token en la zona de monstruos (field)."""
        player = state.players.get(player_id)
        if player is None:
            return False
        field_zone = player.zones.get("field")
        if field_zone is None:
            return False
        token = Card(
            card_id=token_id,
            name=name,
            card_type="token",
            card_subtype="token",
            atk=atk,
            defense=defense,
            level=level,
            position=position if position in ("ATK", "DEF") else "ATK",
            metadata={"is_token": True},
        )
        field_zone.cards.append(token)
        if event_bus is not None:
            event_bus.publish(
                GameEvent(
                    event_type="TOKEN_CREATED",
                    actor_id=player_id,
                    payload={
                        "card_id": token.card_id,
                        "card_name": token.name,
                        "position": token.position,
                    },
                )
            )
        return True

    def _god_key(self, card: Card) -> str | None:
        raw = str(card.metadata.get("god_key") or "").lower()
        if raw in EGYPTIAN_GODS:
            return raw
        if str(card.card_subtype or "").lower() in EGYPTIAN_GODS:
            return str(card.card_subtype).lower()
        tokens = set(card.name.lower().replace(",", " ").split())
        if {"slifer", "cielo"} & tokens:
            return "slifer"
        if {"ra", "alado"} & tokens:
            return "ra"
        if {"obelisk", "obelisco"} & tokens:
            return "obelisk"
        return None

    def required_tributes(self, card: Card) -> int:
        """Calcula los tributos requeridos: 3 para Dioses Egipcios, o según nivel."""
        if self._god_key(card) is not None:
            return 3
        if card.level <= 4:
            return 0
        if card.level <= 6:
            return 1
        return 2

    def can_normal_summon(self, state: GameState, player_id: str, card: Card) -> bool:
        """Verifica fase principal, límite de 1 Invocación Normal/Avanzada por turno y tributos."""
        if state.phase not in ("main_1", "main_2"):
            return False
        player = state.players.get(player_id)
        if player is None:
            return False
        if isinstance(player.resources, dict) and player.resources.get("normal_summoned_turn") == state.turn:
            return False
        player_flags = getattr(player, "flags", None)
        if isinstance(player_flags, dict) and player_flags.get("normal_summoned_turn") == state.turn:
            return False
        player_meta = getattr(player, "metadata", None)
        if isinstance(player_meta, dict) and player_meta.get("normal_summoned_turn") == state.turn:
            return False
        needed = self.required_tributes(card)
        field_zone = player.zones.get("field")
        available = len(field_zone.cards) if field_zone else 0
        return available >= needed

    def summon_monster(
        self,
        state: GameState,
        player_id: str,
        card_id: str,
        tribute_card_ids: list[str] | None = None,
        position: str = "ATK",
        event_bus: EventBus | None = None,
    ) -> bool:
        """Ejecuta una Invocación Normal o Avanzada (por Tributo) desde la mano al campo."""
        player = state.players.get(player_id)
        if player is None:
            return False
        hand_zone = player.zones.get("hand")
        field_zone = player.zones.get("field")
        if hand_zone is None or field_zone is None:
            return False

        card_idx = next((i for i, c in enumerate(hand_zone.cards) if c.card_id == card_id), None)
        if card_idx is None:
            return False

        card = hand_zone.cards[card_idx]
        if not self.can_normal_summon(state, player_id, card):
            return False

        needed = self.required_tributes(card)
        tributes = list(tribute_card_ids or [])
        if len(tributes) != needed:
            return False

        tribute_set = set(tributes)
        if len(tribute_set) != len(tributes):
            return False

        remaining_field: list[Card] = []
        tributed_names: list[str] = []

        for fc in field_zone.cards:
            if fc.card_id in tribute_set:
                tributed_names.append(fc.name)
                self._send_card_to_graveyard_or_vanish(player, fc)
            else:
                remaining_field.append(fc)

        if len(tributed_names) != needed:
            return False

        field_zone.cards = remaining_field
        hand_zone.cards.pop(card_idx)
        card.position = position if position in ("ATK", "DEF") else "ATK"
        field_zone.cards.append(card)

        if isinstance(player.resources, dict):
            player.resources["normal_summoned_turn"] = state.turn
        player_flags = getattr(player, "flags", None)
        if isinstance(player_flags, dict):
            player_flags["normal_summoned_turn"] = state.turn
        player_meta = getattr(player, "metadata", None)
        if isinstance(player_meta, dict):
            player_meta["normal_summoned_turn"] = state.turn

        if event_bus is not None:
            summon_kind = "tribute_summon" if needed > 0 else "normal_summon"
            event_bus.publish(
                GameEvent(
                    event_type="MONSTER_SUMMONED",
                    actor_id=player_id,
                    payload={
                        "card_id": card.card_id,
                        "card_name": card.name,
                        "level": card.level,
                        "position": card.position,
                        "summon_type": summon_kind,
                        "tributes": tributed_names,
                        "to_zone": "field",
                    },
                )
            )
        return True

    def summon_or_activate_egyptian_god(
        self,
        state: GameState,
        player_id: str,
        god_card_id: str,
        tribute_card_ids: list[str] | None = None,
        effect_mode: str = "summon",
        lp_cost: int = 0,
        target_player_id: str | None = None,
        position: str = "ATK",
        event_bus: EventBus | None = None,
    ) -> bool:
        """Función exclusiva para invocar y activar efectos de Slifer, Ra y Obelisco."""
        player = state.players.get(player_id)
        if player is None:
            return False
        hand_zone = player.zones.get("hand")
        field_zone = player.zones.get("field")
        if hand_zone is None or field_zone is None:
            return False

        if effect_mode == "summon":
            idx = next((i for i, c in enumerate(hand_zone.cards) if c.card_id == god_card_id), None)
            if idx is None:
                return False
            god_card = hand_zone.cards[idx]
            god_key = self._god_key(god_card)
            if god_key is None:
                return False

            ok = self.summon_monster(
                state=state,
                player_id=player_id,
                card_id=god_card_id,
                tribute_card_ids=tribute_card_ids,
                position=position,
                event_bus=event_bus,
            )
            if not ok:
                return False

            if god_key == "obelisk":
                god_card.atk = 4000
                god_card.defense = 4000
            elif god_key == "slifer":
                hand_count = len(hand_zone.cards)
                god_card.atk = hand_count * 1000
                god_card.defense = hand_count * 1000
            elif god_key == "ra":
                god_card.atk = max(0, int(god_card.atk))
                god_card.defense = max(0, int(god_card.defense))

            if event_bus is not None:
                event_bus.publish(
                    GameEvent(
                        event_type="EGYPTIAN_GOD_EFFECT",
                        actor_id=player_id,
                        payload={
                            "god": god_key,
                            "card_id": god_card.card_id,
                            "card_name": god_card.name,
                            "effect": "divine_summon",
                            "atk": god_card.atk,
                            "defense": god_card.defense,
                        },
                    )
                )
            return True

        # Activar efecto de un Dios Egipcio ya en campo
        god_card = next((c for c in field_zone.cards if c.card_id == god_card_id), None)
        if god_card is None:
            return False
        god_key = self._god_key(god_card)
        if god_key is None:
            return False

        if god_key == "obelisk" and effect_mode == "tribute_destroy_all":
            tributes = list(tribute_card_ids or [])
            if len(tributes) < 2:
                return False
            tribute_set = set(tributes[:2])
            kept_own: list[Card] = []
            removed_count = 0
            for fc in field_zone.cards:
                if fc.card_id in tribute_set and fc.card_id != god_card.card_id:
                    removed_count += 1
                    self._send_card_to_graveyard_or_vanish(player, fc)
                else:
                    kept_own.append(fc)
            if removed_count < 2:
                return False
            field_zone.cards = kept_own

            rival_id = target_player_id or next((pid for pid in state.players if pid != player_id), "")
            rival = state.players.get(rival_id)
            destroyed_names: list[str] = []
            if rival is not None and "field" in rival.zones:
                for rc in rival.zones["field"].cards:
                    destroyed_names.append(rc.name)
                    self._send_card_to_graveyard_or_vanish(rival, rc)
                rival.zones["field"].cards.clear()

            if event_bus is not None:
                event_bus.publish(
                    GameEvent(
                        event_type="EGYPTIAN_GOD_EFFECT",
                        actor_id=player_id,
                        payload={
                            "god": "obelisk",
                            "card_id": god_card.card_id,
                            "card_name": god_card.name,
                            "effect": "tribute_destroy_all",
                            "destroyed_cards": destroyed_names,
                        },
                    )
                )
            return True

        if god_key == "slifer" and effect_mode == "refresh_stats":
            hand_count = len(hand_zone.cards)
            god_card.atk = hand_count * 1000
            god_card.defense = hand_count * 1000
            if event_bus is not None:
                event_bus.publish(
                    GameEvent(
                        event_type="EGYPTIAN_GOD_EFFECT",
                        actor_id=player_id,
                        payload={
                            "god": "slifer",
                            "card_id": god_card.card_id,
                            "card_name": god_card.name,
                            "effect": "refresh_stats",
                            "atk": god_card.atk,
                            "defense": god_card.defense,
                        },
                    )
                )
            return True

        if god_key == "ra" and effect_mode == "lp_to_atk":
            current_lp = int(player.resources.get("lp", 0))
            max_payable = max(0, current_lp - 1)
            paid = min(max(0, int(lp_cost)), max_payable)
            if paid <= 0:
                return False
            player.resources["lp"] = current_lp - paid
            god_card.atk += paid
            god_card.defense += paid
            if event_bus is not None:
                event_bus.publish(
                    GameEvent(
                        event_type="EGYPTIAN_GOD_EFFECT",
                        actor_id=player_id,
                        payload={
                            "god": "ra",
                            "card_id": god_card.card_id,
                            "card_name": god_card.name,
                            "effect": "lp_to_atk",
                            "lp_paid": paid,
                            "remaining_lp": player.resources["lp"],
                            "atk": god_card.atk,
                        },
                    )
                )
            return True

        return False

    def _collect_and_send_materials(
        self,
        player: PlayerState,
        material_ids: list[str],
        source_zones: tuple[str, ...],
        destination_zone: str = "graveyard",
    ) -> list[Card] | None:
        """Busca materiales únicos en las zonas indicadas y los mueve (tokens desaparecen)."""
        if not material_ids or len(set(material_ids)) != len(material_ids):
            return None
        found: list[Card] = []
        for mid in material_ids:
            located = False
            for zname in source_zones:
                zone = player.zones.get(zname)
                if zone is None:
                    continue
                idx = next((i for i, c in enumerate(zone.cards) if c.card_id == mid), None)
                if idx is not None:
                    found.append(zone.cards.pop(idx))
                    located = True
                    break
            if not located:
                for item in found:
                    orig = player.zones.get(source_zones[0])
                    if orig is not None:
                        orig.cards.append(item)
                return None
        for mat in found:
            if self._is_token(mat):
                continue
            dest = player.zones.get(destination_zone)
            if dest is not None:
                dest.cards.append(mat)
        return found

    def summon_ritual(
        self,
        state: GameState,
        player_id: str,
        ritual_card_id: str,
        tribute_ids: list[str],
        position: str = "ATK",
        event_bus: EventBus | None = None,
    ) -> bool:
        """Invoca por Ritual desde la mano si la suma de niveles tributados >= nivel del monstruo."""
        if state.phase not in ("main_1", "main_2"):
            return False
        player = state.players.get(player_id)
        if player is None:
            return False
        hand = player.zones.get("hand")
        field = player.zones.get("field")
        if hand is None or field is None:
            return False
        card = next((c for c in hand.cards if c.card_id == ritual_card_id), None)
        if card is None:
            return False
        materials = self._collect_and_send_materials(player, tribute_ids, ("hand", "field"), "graveyard")
        if not materials:
            return False
        if sum(max(0, m.level) for m in materials) < max(0, card.level):
            graveyard = player.zones.get("graveyard")
            for m in materials:
                if graveyard and m in graveyard.cards:
                    graveyard.cards.remove(m)
                field.cards.append(m)
            return False

        removed = False
        for i, c in enumerate(hand.cards):
            if c.card_id == card.card_id:
                hand.cards.pop(i)
                removed = True
                break
        if not removed:
            return False

        card.position = position if position in ("ATK", "DEF") else "ATK"
        field.cards.append(card)
        if event_bus is not None:
            event_bus.publish(
                GameEvent(
                    event_type="MONSTER_SUMMONED",
                    actor_id=player_id,
                    payload={
                        "card_id": card.card_id,
                        "card_name": card.name,
                        "summon_type": "ritual_summon",
                        "position": card.position,
                        "to_zone": "field",
                    },
                )
            )
        return True

    def summon_extra_deck(
        self,
        state: GameState,
        player_id: str,
        extra_card_id: str,
        material_ids: list[str],
        summon_type: str = "fusion_summon",
        position: str = "ATK",
        event_bus: EventBus | None = None,
    ) -> bool:
        """Invoca desde extra_deck (fusion, synchro, xyz, pendulum, link) validando materiales."""
        if state.phase not in ("main_1", "main_2"):
            return False
        player = state.players.get(player_id)
        if player is None:
            return False
        extra = player.zones.get("extra_deck")
        field = player.zones.get("field")
        if extra is None or field is None:
            return False
        idx = next((i for i, c in enumerate(extra.cards) if c.card_id == extra_card_id), None)
        if idx is None:
            return False
        card = extra.cards[idx]

        if summon_type == "synchro_summon":
            if len(material_ids) < 2:
                return False
        elif summon_type == "xyz_summon":
            if len(material_ids) < 2:
                return False
        elif summon_type == "link_summon":
            required_links = max(1, int(card.link_rating or card.metadata.get("link_rating", 1)))
            if len(material_ids) < 1 or len(material_ids) > required_links + 2:
                return False
        elif summon_type == "pendulum_summon":
            scale_min = card.metadata.get("scale_min")
            scale_max = card.metadata.get("scale_max")
            if scale_min is not None and scale_max is not None and not (scale_min < card.level < scale_max):
                return False

        dest_zone = "graveyard" if summon_type != "xyz_summon" else "banished"
        materials = self._collect_and_send_materials(player, material_ids, ("field", "hand"), dest_zone)
        if not materials:
            return False

        if summon_type == "synchro_summon":
            if sum(max(0, m.level) for m in materials) != max(0, card.level):
                return False
        elif summon_type == "xyz_summon":
            target_rank = max(1, int(card.rank or card.level or 1))
            if any(m.level != target_rank for m in materials):
                return False

        extra.cards.pop(idx)
        card.position = "ATK" if summon_type == "link_summon" else (position if position in ("ATK", "DEF") else "ATK")
        field.cards.append(card)

        if event_bus is not None:
            event_bus.publish(
                GameEvent(
                    event_type="MONSTER_SUMMONED",
                    actor_id=player_id,
                    payload={
                        "card_id": card.card_id,
                        "card_name": card.name,
                        "summon_type": summon_type,
                        "position": card.position,
                        "to_zone": "field",
                    },
                )
            )
        return True

    def set_card(
        self,
        state: GameState,
        player_id: str,
        card_id: str,
        event_bus: EventBus | None = None,
    ) -> bool:
        """Coloca boca abajo (Set) una Mágica o Trampa desde la mano a su zona correspondiente."""
        if state.phase not in ("main_1", "main_2"):
            return False
        player = state.players.get(player_id)
        if player is None:
            return False
        hand = player.zones.get("hand")
        st_zone = player.zones.get("spell_trap_zone")
        field_spell_zone = player.zones.get("field_spell")
        if hand is None or st_zone is None:
            return False

        idx = next((i for i, c in enumerate(hand.cards) if c.card_id == card_id), None)
        if idx is None:
            return False

        card = hand.cards[idx]
        if card.card_type not in ("spell", "trap"):
            return False

        subtype = (card.card_subtype or "normal").lower()
        graveyard = player.zones.get("graveyard")

        if card.card_type == "spell" and subtype == "field" and field_spell_zone is not None:
            if len(field_spell_zone.cards) >= 1:
                old_field = field_spell_zone.cards.pop(0)
                if graveyard is not None and not self._is_token(old_field):
                    graveyard.cards.append(old_field)
            hand.cards.pop(idx)
            card.position = "SET"
            card.metadata["set_turn"] = state.turn
            field_spell_zone.cards.append(card)
            dest_name = "field_spell"
        else:
            if len(st_zone.cards) >= 5:
                return False
            hand.cards.pop(idx)
            card.position = "SET"
            card.metadata["set_turn"] = state.turn
            st_zone.cards.append(card)
            dest_name = "spell_trap_zone"

        if event_bus is not None:
            event_bus.publish(
                GameEvent(
                    event_type="CARD_SET",
                    actor_id=player_id,
                    payload={
                        "card_id": card.card_id,
                        "card_name": card.name,
                        "card_type": card.card_type,
                        "card_subtype": subtype,
                        "to_zone": dest_name,
                        "zone_label": self.format_label(dest_name),
                    },
                )
            )
        return True

    def can_activate_spell_trap(
        self,
        state: GameState,
        player_id: str,
        card: Card,
        from_zone: str,
        in_response_to: str | None = None,
    ) -> bool:
        """Evalúa si una Mágica o Trampa puede activarse en el estado y fase actuales."""
        if card.card_type not in ("spell", "trap"):
            return False

        is_owner_turn = state.active_player_id == player_id
        subtype = (card.card_subtype or "normal").lower()
        set_turn = card.metadata.get("set_turn")

        if card.card_type == "spell":
            if subtype not in SPELL_SUBTYPES:
                return False
            if subtype == "quick_play":
                if from_zone == "hand":
                    return is_owner_turn and state.phase in ("main_1", "main_2", "battle")
                if from_zone == "spell_trap_zone":
                    if set_turn is None or int(set_turn) >= state.turn:
                        return False
                    return state.phase in ("draw", "standby", "main_1", "battle", "main_2", "end")
                return False

            if from_zone != "hand":
                return False
            return is_owner_turn and state.phase in ("main_1", "main_2")

        # Trampas: no pueden activarse en el mismo turno en que fueron colocadas (salvo efecto explícito)
        if subtype not in TRAP_SUBTYPES:
            return False
        if from_zone != "spell_trap_zone":
            return False
        if set_turn is None or int(set_turn) >= state.turn:
            return bool(card.metadata.get("can_activate_set_turn", False))
        if subtype == "counter":
            return in_response_to is not None
        return state.phase in ("draw", "standby", "main_1", "battle", "main_2", "end")

    def activate_spell_trap(
        self,
        state: GameState,
        player_id: str,
        card_id: str,
        from_zone: str = "hand",
        in_response_to: str | None = None,
        event_bus: EventBus | None = None,
    ) -> bool:
        """Activa una Mágica o Trampa válida, la registra en cadena si aplica y emite evento."""
        bus = event_bus or self.event_bus
        player = state.players.get(player_id)
        if player is None:
            return False
        zone = player.zones.get(from_zone)
        if zone is None:
            return False

        idx = next((i for i, c in enumerate(zone.cards) if c.card_id == card_id), None)
        if idx is None:
            return False

        card = zone.cards[idx]
        if not self.can_activate_spell_trap(state, player_id, card, from_zone, in_response_to):
            return False

        subtype = (card.card_subtype or "normal").lower()
        spell_speed = _spell_speed_for_card(card, subtype)

        if hasattr(self, "chains") and self.chains is not None and hasattr(self.chains, "can_chain"):
            if not self.chains.can_chain(spell_speed):
                return False

        card.position = "ATK"

        if card.card_type == "spell" and subtype == "field":
            field_spell_zone = player.zones.get("field_spell")
            graveyard = player.zones.get("graveyard")
            if field_spell_zone is not None:
                if len(field_spell_zone.cards) >= 1:
                    old_field = field_spell_zone.cards.pop(0)
                    if graveyard is not None and not self._is_token(old_field):
                        graveyard.cards.append(old_field)
                zone.cards.pop(idx)
                field_spell_zone.cards.append(card)
                dest_zone = "field_spell"
            else:
                return False
        elif from_zone == "hand" and (
            card.card_type == "trap" or subtype in ("continuous", "equip", "quick_play")
        ):
            st_zone = player.zones.get("spell_trap_zone")
            if st_zone is None or len(st_zone.cards) >= 5:
                return False
            zone.cards.pop(idx)
            st_zone.cards.append(card)
            dest_zone = "spell_trap_zone"
        else:
            dest_zone = from_zone

        if hasattr(self, "chains") and self.chains is not None:
            add_link = getattr(self.chains, "add_link", None)
            if callable(add_link):
                try:
                    add_link(
                        state=state,
                        player_id=player_id,
                        source_id=card.card_id,
                        source_name=card.name,
                        spell_speed=spell_speed,
                        effect_type=f"{card.card_type}_{subtype}",
                        payload={"from_zone": from_zone, "to_zone": dest_zone, "in_response_to": in_response_to},
                    )
                except TypeError:
                    pass

        if bus is not None:
            bus.publish(
                GameEvent(
                    event_type="CARD_ACTIVATED",
                    actor_id=player_id,
                    payload={
                        "card_id": card.card_id,
                        "card_name": card.name,
                        "card_type": card.card_type,
                        "card_subtype": subtype,
                        "spell_speed": spell_speed,
                        "from_zone": from_zone,
                        "to_zone": dest_zone,
                    },
                )
            )
        return True

    def change_position(
        self,
        state: GameState,
        player_id: str,
        card_id: str,
        new_position: str,
        event_bus: EventBus | None = None,
    ) -> bool:
        """Cambia un monstruo propio entre ATK y DEF en fase principal (1 vez por turno, sin haber atacado)."""
        bus = event_bus or self.event_bus
        if state.phase not in ("main_1", "main_2") or state.active_player_id != player_id:
            return False
        if new_position not in ("ATK", "DEF"):
            return False

        player = state.players.get(player_id)
        if player is None:
            return False
        field_zone = player.zones.get("field")
        if field_zone is None:
            return False

        card = next((c for c in field_zone.cards if c.card_id == card_id), None)
        if card is None or card.position == new_position:
            return False
        if card.metadata.get("attacked_turn") == state.turn:
            return False
        if card.metadata.get("position_changed_turn") == state.turn:
            return False

        card.position = new_position
        card.metadata["position_changed_turn"] = state.turn
        if bus is not None:
            bus.publish(
                GameEvent(
                    event_type="POSITION_CHANGED",
                    actor_id=player_id,
                    payload={
                        "card_id": card.card_id,
                        "card_name": card.name,
                        "new_position": new_position,
                    },
                )
            )
        return True

    def attack_monster(
        self,
        state: GameState,
        attacker_player_id: str,
        attacker_card_id: str,
        defender_player_id: str,
        target_card_id: str | None = None,
        event_bus: EventBus | None = None,
    ) -> dict[str, Any]:
        """Resuelve un ataque de un monstruo en ATK contra otro monstruo o ataque directo."""
        bus = event_bus or self.event_bus
        if state.phase != "battle" or state.active_player_id != attacker_player_id:
            return {"ok": False, "reason": "invalid_phase_or_turn"}

        atk_player = state.players.get(attacker_player_id)
        def_player = state.players.get(defender_player_id)
        if atk_player is None or def_player is None:
            return {"ok": False, "reason": "player_not_found"}

        atk_field = atk_player.zones.get("field")
        def_field = def_player.zones.get("field")
        if atk_field is None or def_field is None:
            return {"ok": False, "reason": "field_not_found"}

        attacker = next((c for c in atk_field.cards if c.card_id == attacker_card_id), None)
        if attacker is None or attacker.position != "ATK":
            return {"ok": False, "reason": "invalid_attacker"}
        if attacker.metadata.get("attacked_turn") == state.turn:
            return {"ok": False, "reason": "already_attacked"}

        attacker.metadata["attacked_turn"] = state.turn
        atk_val = max(0, int(attacker.atk))
        lp_damage = 0
        destroyed_ids: list[str] = []

        if target_card_id is None:
            if len(def_field.cards) > 0:
                return {"ok": False, "reason": "must_target_defender_monster"}
            lp_damage = atk_val
            def_player.resources["lp"] = int(def_player.resources.get("lp", 8000)) - lp_damage
        else:
            defender = next((c for c in def_field.cards if c.card_id == target_card_id), None)
            if defender is None:
                return {"ok": False, "reason": "target_not_found"}

            if defender.position == "ATK":
                def_val = max(0, int(defender.atk))
                if atk_val > def_val:
                    lp_damage = atk_val - def_val
                    def_player.resources["lp"] = int(def_player.resources.get("lp", 8000)) - lp_damage
                    def_field.cards.remove(defender)
                    self._send_card_to_graveyard_or_vanish(def_player, defender)
                    destroyed_ids.append(defender.card_id)
                elif atk_val < def_val:
                    lp_damage = def_val - atk_val
                    atk_player.resources["lp"] = int(atk_player.resources.get("lp", 8000)) - lp_damage
                    atk_field.cards.remove(attacker)
                    self._send_card_to_graveyard_or_vanish(atk_player, attacker)
                    destroyed_ids.append(attacker.card_id)
                else:
                    def_field.cards.remove(defender)
                    atk_field.cards.remove(attacker)
                    self._send_card_to_graveyard_or_vanish(def_player, defender)
                    self._send_card_to_graveyard_or_vanish(atk_player, attacker)
                    destroyed_ids.extend([defender.card_id, attacker.card_id])
            else:
                def_val = max(0, int(defender.defense))
                defender.position = "ATK"
                if atk_val > def_val:
                    def_field.cards.remove(defender)
                    self._send_card_to_graveyard_or_vanish(def_player, defender)
                    destroyed_ids.append(defender.card_id)
                elif atk_val < def_val:
                    lp_damage = def_val - atk_val
                    atk_player.resources["lp"] = int(atk_player.resources.get("lp", 8000)) - lp_damage

        if bus is not None:
            bus.publish(
                GameEvent(
                    event_type="ATTACK_RESOLVED",
                    actor_id=attacker_player_id,
                    payload={
                        "attacker_id": attacker.card_id,
                        "target_card_id": target_card_id,
                        "lp_damage": lp_damage,
                        "destroyed_ids": destroyed_ids,
                    },
                )
            )
        return {"ok": True, "lp_damage": lp_damage, "destroyed_ids": destroyed_ids}

    def check_victory(self, state: GameState, deck_out_player_id: str | None = None) -> PlayerState | None:
        """Determina ganador si un jugador llega a 0 LP o pierde por mazo vacío (deck out)."""
        loser_ids: set[str] = set()
        if deck_out_player_id in state.players:
            loser_ids.add(deck_out_player_id)

        for pid, player in state.players.items():
            if int(player.resources.get("lp", 8000)) <= 0:
                loser_ids.add(pid)

        if not loser_ids:
            return None

        remaining = [pid for pid in state.players if pid not in loser_ids]
        if len(remaining) == 1:
            return state.players[remaining[0]]
        return None