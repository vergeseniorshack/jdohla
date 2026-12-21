from __future__ import annotations

import copy
import json
import random
import threading
import uuid
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

from card_tcg_ia.api.infra.idempotency import (
    MAX_BANLIST_ITEMS,
    MAX_CUBE_PAYLOAD_CARDS,
    MAX_DECK_PAYLOAD_CARDS,
    ensure_safe_card_list,
    ensure_safe_string,
)

SupportedDraftTCG = Literal["duel_monsters", "pokemon", "magic", "generic"]
DraftMode = Literal["booster_draft", "cube_draft", "sealed"]
DraftStatus = Literal["waiting", "drafting", "deckbuilding", "completed"]


BASIC_UNLIMITED_CARDS: dict[str, set[str]] = {
    "magic": {
        "plains",
        "island",
        "swamp",
        "mountain",
        "forest",
        "wastes",
        "basic_plains",
        "basic_island",
        "basic_swamp",
        "basic_mountain",
        "basic_forest",
    },
    "pokemon": {
        "basic_fire_energy",
        "basic_water_energy",
        "basic_grass_energy",
        "basic_lightning_energy",
        "basic_psychic_energy",
        "basic_fighting_energy",
        "basic_darkness_energy",
        "basic_metal_energy",
        "fire_energy",
        "water_energy",
        "grass_energy",
        "lightning_energy",
        "psychic_energy",
        "fighting_energy",
        "darkness_energy",
        "metal_energy",
    },
    "duel_monsters": set(),
    "generic": set(),
}


DEFAULT_CUBE_POOLS: dict[str, list[dict[str, str]]] = {
    "duel_monsters": [
        {"card_id": f"ygo-cube-{i:03d}", "rarity": ("common" if i % 4 else "ultra_rare")}
        for i in range(1, 181)
    ],
    "pokemon": [
        {"card_id": f"pkm-cube-{i:03d}", "rarity": ("common" if i % 4 else "holo_rare")}
        for i in range(1, 181)
    ],
    "magic": [
        {"card_id": f"mtg-cube-{i:03d}", "rarity": ("common" if i % 4 else "mythic")}
        for i in range(1, 181)
    ],
    "generic": [
        {"card_id": f"gen-cube-{i:03d}", "rarity": "common"}
        for i in range(1, 121)
    ],
}


class CustomRuleset(BaseModel):
    ruleset_id: str
    tcg_id: SupportedDraftTCG
    name: str = Field(min_length=2, max_length=120)
    description: str = ""
    min_deck_size: int = Field(ge=1)
    max_deck_size: int = Field(ge=1)
    max_copies_per_card: int = Field(ge=1)
    singleton: bool = False
    allowed_rarities: list[str] = Field(default_factory=list)
    banned_cards: list[str] = Field(default_factory=list)
    restricted_cards: dict[str, int] = Field(default_factory=dict)
    starting_life: int | None = None
    prize_cards: int | None = None
    created_by: str | None = None
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class DraftSeat(BaseModel):
    seat_number: int = Field(ge=0)
    user_id: str
    is_bot: bool = False
    active_pack: list[dict[str, str]] = Field(default_factory=list)
    pending_choice: str | None = None
    drafted_pool: list[dict[str, str]] = Field(default_factory=list)
    submitted_deck: list[str] | None = None


class DraftPickRecord(BaseModel):
    room_id: str
    user_id: str
    seat_number: int
    pack_number: int
    pick_number: int
    card_id: str
    picked_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class DraftRoom(BaseModel):
    room_id: str
    tcg_id: SupportedDraftTCG
    mode: DraftMode = "booster_draft"
    status: DraftStatus = "waiting"
    ruleset_id: str | None = None
    host_user_id: str
    max_seats: int = Field(default=4, ge=2, le=16)
    packs_per_player: int = Field(default=3, ge=1, le=12)
    pack_size: int = Field(default=15, ge=1, le=30)
    current_pack_number: int = 0
    pick_number_in_pack: int = 0
    cube_pool: list[dict[str, str]] = Field(default_factory=list)
    unopened_packs: dict[str, list[list[dict[str, str]]]] = Field(default_factory=dict)
    seats: list[DraftSeat] = Field(default_factory=list)
    picks_history: list[DraftPickRecord] = Field(default_factory=list)
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


def default_limited_ruleset_for_tcg(tcg_id: str) -> CustomRuleset:
    key = tcg_id.strip().lower()
    if key == "duel_monsters":
        return CustomRuleset(
            ruleset_id="preset-ygo-battle-pack",
            tcg_id="duel_monsters",
            name="YGO Battle Pack Limited",
            description="Formato Limited/Cube de 20 a 40 cartas sin límite de copias del pool.",
            min_deck_size=20,
            max_deck_size=40,
            max_copies_per_card=99,
            starting_life=8000,
        )
    if key == "pokemon":
        return CustomRuleset(
            ruleset_id="preset-pokemon-build-battle",
            tcg_id="pokemon",
            name="Pokémon Build & Battle (40-Card / 4-Prize)",
            description="Formato Prerelease Limited de 40 cartas exactas y 4 premios.",
            min_deck_size=40,
            max_deck_size=40,
            max_copies_per_card=99,
            prize_cards=4,
        )
    if key == "magic":
        return CustomRuleset(
            ruleset_id="preset-magic-limited-40",
            tcg_id="magic",
            name="Magic Booster/Cube Limited (40+)",
            description="Formato Limited clásico de mínimo 40 cartas con tierras básicas ilimitadas.",
            min_deck_size=40,
            max_deck_size=100,
            max_copies_per_card=99,
            starting_life=20,
        )
    return CustomRuleset(
        ruleset_id="preset-generic-limited",
        tcg_id="generic",
        name="Generic Limited",
        min_deck_size=20,
        max_deck_size=60,
        max_copies_per_card=99,
    )


def validate_deck_against_custom_ruleset(
    *,
    ruleset: CustomRuleset,
    deck_cards: list[str],
    card_rarities: dict[str, str] | None = None,
    drafted_pool_cards: list[str] | None = None,
) -> dict[str, Any]:
    clean_deck = ensure_safe_card_list(
        deck_cards, field_name="deck_cards", max_items=MAX_DECK_PAYLOAD_CARDS
    )
    violations: list[str] = []
    total = len(clean_deck)

    if total < ruleset.min_deck_size:
        violations.append(
            f"El mazo tiene {total} cartas; el mínimo requerido es {ruleset.min_deck_size}."
        )
    if total > ruleset.max_deck_size:
        violations.append(
            f"El mazo tiene {total} cartas; el máximo permitido es {ruleset.max_deck_size}."
        )

    unlimited_basics = BASIC_UNLIMITED_CARDS.get(ruleset.tcg_id, set())
    banned_set = {c.strip().lower() for c in ruleset.banned_cards}
    restricted_map = {k.strip().lower(): int(v) for k, v in ruleset.restricted_cards.items()}
    allowed_rarities = {r.strip().lower() for r in ruleset.allowed_rarities if r.strip()}

    counts = Counter(clean_deck)
    max_copies = 1 if ruleset.singleton else ruleset.max_copies_per_card

    for card_id, qty in counts.items():
        norm = card_id.strip().lower()
        if norm in banned_set:
            violations.append(f"La carta '{card_id}' está prohibida en '{ruleset.name}'.")
        if norm not in unlimited_basics:
            card_limit = min(max_copies, restricted_map.get(norm, max_copies))
            if qty > card_limit:
                violations.append(
                    f"La carta '{card_id}' tiene {qty} copias (límite permitido: {card_limit})."
                )
        if allowed_rarities and card_rarities and norm not in unlimited_basics:
            rarity = (card_rarities.get(card_id) or card_rarities.get(norm) or "").strip().lower()
            if rarity and rarity not in allowed_rarities:
                violations.append(
                    f"La carta '{card_id}' tiene rareza '{rarity}', no permitida en '{ruleset.name}'."
                )

    if drafted_pool_cards is not None:
        pool_counts = Counter(drafted_pool_cards)
        for card_id, qty in counts.items():
            norm = card_id.strip().lower()
            if norm in unlimited_basics:
                continue
            available = pool_counts.get(card_id, 0)
            if qty > available:
                violations.append(
                    f"La carta '{card_id}' requiere {qty} copia(s), pero solo tienes {available} en tu pool drafteado."
                )

    return {
        "is_legal": len(violations) == 0,
        "ruleset_id": ruleset.ruleset_id,
        "tcg_id": ruleset.tcg_id,
        "total_cards": total,
        "violations": violations,
    }


class DraftAndFormatService:
    """
    Motor Multi-TCG para Formatos Personalizados, Cube, Booster Draft y Sealed
    protegido con RLock, transacciones PostgreSQL 17 FOR UPDATE y Fog of War por asiento.
    """

    def __init__(self, dsn: str | None = None) -> None:
        self._dsn = dsn
        self._lock = threading.RLock()
        self._rulesets: dict[str, CustomRuleset] = {}
        self._rooms: dict[str, DraftRoom] = {}
        for tcg in ("duel_monsters", "pokemon", "magic"):
            preset = default_limited_ruleset_for_tcg(tcg)
            self._rulesets[preset.ruleset_id] = preset

    # --- Custom Rulesets ---

    def create_ruleset(
        self,
        *,
        tcg_id: SupportedDraftTCG,
        name: str,
        description: str = "",
        min_deck_size: int = 40,
        max_deck_size: int = 60,
        max_copies_per_card: int = 3,
        singleton: bool = False,
        allowed_rarities: list[str] | None = None,
        banned_cards: list[str] | None = None,
        restricted_cards: dict[str, int] | None = None,
        starting_life: int | None = None,
        prize_cards: int | None = None,
        created_by: str | None = None,
    ) -> CustomRuleset:
        clean_name = ensure_safe_string(name, field_name="name", max_len=120)
        clean_desc = ensure_safe_string(description, field_name="description", max_len=600)
        if max_deck_size < min_deck_size:
            raise ValueError("max_deck_size no puede ser menor que min_deck_size.")
        if max_deck_size > MAX_DECK_PAYLOAD_CARDS:
            raise ValueError(
                f"max_deck_size no puede superar el tope de seguridad ({MAX_DECK_PAYLOAD_CARDS})."
            )

        clean_banned = ensure_safe_card_list(
            banned_cards or [], field_name="banned_cards", max_items=MAX_BANLIST_ITEMS
        )
        if restricted_cards and len(restricted_cards) > MAX_BANLIST_ITEMS:
            raise ValueError(f"restricted_cards excede el límite de {MAX_BANLIST_ITEMS} entradas.")

        with self._lock:
            ruleset = CustomRuleset(
                ruleset_id=f"fmt-{tcg_id}-{uuid.uuid4().hex[:8]}",
                tcg_id=tcg_id,
                name=clean_name,
                description=clean_desc,
                min_deck_size=min_deck_size,
                max_deck_size=max_deck_size,
                max_copies_per_card=1 if singleton else max_copies_per_card,
                singleton=singleton,
                allowed_rarities=allowed_rarities or [],
                banned_cards=clean_banned,
                restricted_cards=restricted_cards or {},
                starting_life=starting_life,
                prize_cards=prize_cards,
                created_by=created_by,
            )
            self._rulesets[ruleset.ruleset_id] = ruleset
            self._persist_ruleset_db(ruleset)
            return ruleset

    def list_rulesets(self, tcg_id: str | None = None) -> list[CustomRuleset]:
        with self._lock:
            self._hydrate_rulesets_from_db()
            items = list(self._rulesets.values())
        if tcg_id:
            key = tcg_id.strip().lower()
            items = [r for r in items if r.tcg_id == key]
        return sorted(items, key=lambda r: r.ruleset_id)

    def get_ruleset(self, ruleset_id: str) -> CustomRuleset | None:
        with self._lock:
            if ruleset_id in self._rulesets:
                return self._rulesets[ruleset_id]
            self._hydrate_rulesets_from_db()
            return self._rulesets.get(ruleset_id)

    # --- Draft / Cube / Sealed Rooms ---

    def create_room(
        self,
        *,
        tcg_id: SupportedDraftTCG,
        host_user_id: str,
        mode: DraftMode = "booster_draft",
        ruleset_id: str | None = None,
        max_seats: int = 4,
        packs_per_player: int = 3,
        pack_size: int = 15,
        cube_cards: list[Any] | None = None,
        auto_fill_bots: bool = False,
    ) -> DraftRoom:
        clean_host = ensure_safe_string(host_user_id, field_name="host_user_id", max_len=64)
        if cube_cards and len(cube_cards) > MAX_CUBE_PAYLOAD_CARDS:
            raise ValueError(
                f"cube_cards contiene {len(cube_cards)} elementos; el máximo permitido es {MAX_CUBE_PAYLOAD_CARDS}."
            )

        with self._lock:
            if ruleset_id is not None and self.get_ruleset(ruleset_id) is None:
                raise KeyError(f"Ruleset '{ruleset_id}' no existe.")
            effective_ruleset_id = (
                ruleset_id or default_limited_ruleset_for_tcg(tcg_id).ruleset_id
            )

            normalized_cube = self._normalize_card_entries(tcg_id, cube_cards)
            room = DraftRoom(
                room_id=f"draft-{tcg_id}-{uuid.uuid4().hex[:8]}",
                tcg_id=tcg_id,
                mode=mode,
                status="waiting",
                ruleset_id=effective_ruleset_id,
                host_user_id=clean_host,
                max_seats=max_seats,
                packs_per_player=packs_per_player,
                pack_size=pack_size,
                cube_pool=normalized_cube,
                seats=[DraftSeat(seat_number=0, user_id=clean_host, is_bot=False)],
            )

            if auto_fill_bots:
                for seat_idx in range(1, max_seats):
                    room.seats.append(
                        DraftSeat(
                            seat_number=seat_idx,
                            user_id=f"draft_bot_{seat_idx}",
                            is_bot=True,
                        )
                    )

            self._rooms[room.room_id] = room
            self._persist_room_db(room)
            return room

    def join_room(self, room_id: str, user_id: str, *, is_bot: bool = False) -> DraftRoom:
        clean_uid = ensure_safe_string(user_id, field_name="user_id", max_len=64)
        with self._lock:
            room = self.get_room(room_id)
            if room is None:
                raise KeyError(f"Sala '{room_id}' no encontrada.")
            if room.status != "waiting":
                raise ValueError("No puedes unirte a una sala que ya inició.")
            if any(s.user_id == clean_uid for s in room.seats):
                return room
            if len(room.seats) >= room.max_seats:
                raise ValueError("La sala ya alcanzó el máximo de asientos.")

            next_seat = len(room.seats)
            room.seats.append(DraftSeat(seat_number=next_seat, user_id=clean_uid, is_bot=is_bot))
            self._persist_room_db(room)
            return room

    def start_room(self, room_id: str, *, rng_seed: int | None = None) -> DraftRoom:
        with self._lock:
            room = self.get_room(room_id)
            if room is None:
                raise KeyError(f"Sala '{room_id}' no encontrada.")
            if room.status != "waiting":
                raise ValueError(f"La sala ya está en estado '{room.status}'.")
            if len(room.seats) < 2:
                raise ValueError("Se requieren al menos 2 participantes para iniciar la sala.")

            rng = random.Random(rng_seed)
            base_pool = (
                list(room.cube_pool) if room.cube_pool else list(DEFAULT_CUBE_POOLS[room.tcg_id])
            )
            needed = len(room.seats) * room.packs_per_player * room.pack_size

            expanded_pool: list[dict[str, str]] = []
            while len(expanded_pool) < needed:
                chunk = copy.deepcopy(base_pool)
                rng.shuffle(chunk)
                expanded_pool.extend(chunk)
            expanded_pool = expanded_pool[:needed]

            cursor = 0
            if room.mode == "sealed":
                cards_per_player = room.packs_per_player * room.pack_size
                for seat in room.seats:
                    seat.drafted_pool = expanded_pool[cursor : cursor + cards_per_player]
                    seat.active_pack = []
                    cursor += cards_per_player
                room.current_pack_number = room.packs_per_player
                room.pick_number_in_pack = 0
                room.status = "deckbuilding"
            else:
                unopened: dict[str, list[list[dict[str, str]]]] = {}
                for seat in room.seats:
                    seat_packs: list[list[dict[str, str]]] = []
                    for _ in range(room.packs_per_player):
                        seat_packs.append(expanded_pool[cursor : cursor + room.pack_size])
                        cursor += room.pack_size
                    seat.active_pack = seat_packs[0]
                    unopened[str(seat.seat_number)] = seat_packs[1:]
                room.unopened_packs = unopened
                room.current_pack_number = 1
                room.pick_number_in_pack = 1
                room.status = "drafting"
                self._auto_stage_bot_choices(room)

            self._persist_room_db(room)
            return room

    def make_pick(self, room_id: str, user_id: str, card_id: str) -> DraftRoom:
        clean_uid = ensure_safe_string(user_id, field_name="user_id", max_len=64)
        clean_cid = ensure_safe_string(card_id, field_name="card_id", max_len=120)

        with self._lock:
            room = self.get_room(room_id)
            if room is None:
                raise KeyError(f"Sala '{room_id}' no encontrada.")
            if room.status != "drafting":
                raise ValueError(
                    f"La sala no está en fase de picks (estado actual: '{room.status}')."
                )

            seat = next((s for s in room.seats if s.user_id == clean_uid), None)
            if seat is None:
                raise KeyError(f"El usuario '{clean_uid}' no ocupa un asiento en la sala.")
            if seat.pending_choice is not None:
                raise ValueError(
                    "Ya registraste tu pick para este turno; esperando al resto de la mesa."
                )
            if not any(c["card_id"] == clean_cid for c in seat.active_pack):
                raise ValueError(f"La carta '{clean_cid}' no está en tu sobre actual.")

            seat.pending_choice = clean_cid
            self._auto_stage_bot_choices(room)

            new_picks: list[DraftPickRecord] = []
            if all((not s.active_pack) or (s.pending_choice is not None) for s in room.seats):
                new_picks = self._resolve_simultaneous_picks_and_pass(room)

            self._persist_room_db(room, new_picks=new_picks)
            return room

    def submit_temporary_deck(
        self,
        room_id: str,
        user_id: str,
        deck_cards: list[str],
    ) -> dict[str, Any]:
        clean_uid = ensure_safe_string(user_id, field_name="user_id", max_len=64)
        clean_deck = ensure_safe_card_list(
            deck_cards, field_name="deck_cards", max_items=MAX_DECK_PAYLOAD_CARDS
        )

        with self._lock:
            room = self.get_room(room_id)
            if room is None:
                raise KeyError(f"Sala '{room_id}' no encontrada.")
            if room.status not in {"deckbuilding", "completed"}:
                raise ValueError("El draft aún no ha finalizado para registrar el mazo.")

            seat = next((s for s in room.seats if s.user_id == clean_uid), None)
            if seat is None:
                raise KeyError(f"El usuario '{clean_uid}' no pertenece a la sala.")

            ruleset = (
                self.get_ruleset(room.ruleset_id)
                if room.ruleset_id
                else default_limited_ruleset_for_tcg(room.tcg_id)
            ) or default_limited_ruleset_for_tcg(room.tcg_id)

            pool_ids = [c["card_id"] for c in seat.drafted_pool]
            rarity_map = {c["card_id"]: c.get("rarity", "common") for c in seat.drafted_pool}

            validation = validate_deck_against_custom_ruleset(
                ruleset=ruleset,
                deck_cards=clean_deck,
                card_rarities=rarity_map,
                drafted_pool_cards=pool_ids,
            )
            if not validation["is_legal"]:
                return validation

            seat.submitted_deck = list(clean_deck)
            if all(s.is_bot or s.submitted_deck is not None for s in room.seats):
                room.status = "completed"

            self._persist_room_db(room)
            return {
                **validation,
                "room_status": room.status,
                "submitted_cards": len(clean_deck),
            }

    def get_room(self, room_id: str) -> DraftRoom | None:
        with self._lock:
            return self._rooms.get(room_id)

    def get_room_view(
        self,
        room_id: str,
        viewer_user_id: str | None = None,
        *,
        reveal_all: bool = False,
    ) -> dict[str, Any]:
        with self._lock:
            room = self.get_room(room_id)
            if room is None:
                raise KeyError(f"Sala '{room_id}' no encontrada.")

            pass_direction = (
                "none"
                if room.mode == "sealed"
                else ("left" if room.current_pack_number % 2 == 1 else "right")
            )

            seats_view: list[dict[str, Any]] = []
            for s in room.seats:
                can_see_private = reveal_all or (
                    viewer_user_id is not None and viewer_user_id == s.user_id
                )
                seats_view.append(
                    {
                        "seat_number": s.seat_number,
                        "user_id": s.user_id,
                        "is_bot": s.is_bot,
                        "has_picked_this_step": s.pending_choice is not None,
                        "active_pack_count": len(s.active_pack),
                        "active_pack": list(s.active_pack) if can_see_private else [],
                        "drafted_pool_count": len(s.drafted_pool),
                        "drafted_pool": list(s.drafted_pool) if can_see_private else [],
                        "deck_submitted": s.submitted_deck is not None,
                    }
                )

            return {
                "room_id": room.room_id,
                "tcg_id": room.tcg_id,
                "mode": room.mode,
                "status": room.status,
                "ruleset_id": room.ruleset_id,
                "host_user_id": room.host_user_id,
                "max_seats": room.max_seats,
                "packs_per_player": room.packs_per_player,
                "pack_size": room.pack_size,
                "current_pack_number": room.current_pack_number,
                "pick_number_in_pack": room.pick_number_in_pack,
                "pass_direction": pass_direction,
                "seats": seats_view,
                "total_picks_recorded": len(room.picks_history),
            }

    # --- Internals ---

    def _normalize_card_entries(
        self, tcg_id: str, raw_cards: list[Any] | None
    ) -> list[dict[str, str]]:
        if not raw_cards:
            return []
        normalized: list[dict[str, str]] = []
        for idx, item in enumerate(raw_cards):
            if isinstance(item, str):
                cid = ensure_safe_string(item, field_name=f"cube_cards[{idx}]", max_len=120)
                normalized.append({"card_id": cid, "rarity": "common"})
            elif isinstance(item, dict) and item.get("card_id"):
                cid = ensure_safe_string(
                    str(item["card_id"]), field_name=f"cube_cards[{idx}].card_id", max_len=120
                )
                rar = ensure_safe_string(
                    str(item.get("rarity", "common")),
                    field_name=f"cube_cards[{idx}].rarity",
                    max_len=32,
                )
                normalized.append({"card_id": cid, "rarity": rar})
        return normalized

    def _auto_stage_bot_choices(self, room: DraftRoom) -> None:
        for seat in room.seats:
            if seat.is_bot and seat.active_pack and seat.pending_choice is None:
                seat.pending_choice = seat.active_pack[0]["card_id"]

    def _resolve_simultaneous_picks_and_pass(self, room: DraftRoom) -> list[DraftPickRecord]:
        new_picks: list[DraftPickRecord] = []
        for seat in room.seats:
            if not seat.active_pack or seat.pending_choice is None:
                continue
            chosen_id = seat.pending_choice
            idx = next(
                (i for i, c in enumerate(seat.active_pack) if c["card_id"] == chosen_id),
                0,
            )
            picked_card = seat.active_pack.pop(idx)
            seat.drafted_pool.append(picked_card)
            seat.pending_choice = None

            rec = DraftPickRecord(
                room_id=room.room_id,
                user_id=seat.user_id,
                seat_number=seat.seat_number,
                pack_number=room.current_pack_number,
                pick_number=room.pick_number_in_pack,
                card_id=picked_card["card_id"],
            )
            room.picks_history.append(rec)
            new_picks.append(rec)

        if any(len(s.active_pack) > 0 for s in room.seats):
            n = len(room.seats)
            current_packs = [s.active_pack for s in room.seats]
            step = 1 if (room.current_pack_number % 2 == 1) else -1
            for i, seat in enumerate(room.seats):
                source_idx = (i - step) % n
                seat.active_pack = current_packs[source_idx]
            room.pick_number_in_pack += 1
            self._auto_stage_bot_choices(room)
            return new_picks

        if room.current_pack_number < room.packs_per_player:
            room.current_pack_number += 1
            room.pick_number_in_pack = 1
            for seat in room.seats:
                remaining = room.unopened_packs.get(str(seat.seat_number), [])
                seat.active_pack = remaining.pop(0) if remaining else []
            self._auto_stage_bot_choices(room)
        else:
            room.pick_number_in_pack = 0
            room.status = "deckbuilding"

        return new_picks

    # --- Transacciones PostgreSQL 17 con SELECT ... FOR UPDATE ---

    def _persist_ruleset_db(self, ruleset: CustomRuleset) -> None:
        if not self._dsn:
            return
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO custom_rulesets (
                            ruleset_id, tcg_id, name, description, min_deck_size, max_deck_size,
                            max_copies_per_card, singleton, allowed_rarities, banned_cards,
                            restricted_cards, starting_life, prize_cards, created_by
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s, %s, %s)
                        ON CONFLICT (ruleset_id) DO UPDATE SET
                            name = EXCLUDED.name,
                            description = EXCLUDED.description
                        """,
                        (
                            ruleset.ruleset_id,
                            ruleset.tcg_id,
                            ruleset.name,
                            ruleset.description,
                            ruleset.min_deck_size,
                            ruleset.max_deck_size,
                            ruleset.max_copies_per_card,
                            ruleset.singleton,
                            json.dumps(ruleset.allowed_rarities),
                            json.dumps(ruleset.banned_cards),
                            json.dumps(ruleset.restricted_cards),
                            ruleset.starting_life,
                            ruleset.prize_cards,
                            ruleset.created_by,
                        ),
                    )
                conn.commit()
        except Exception:
            return

    def _hydrate_rulesets_from_db(self) -> None:
        if not self._dsn:
            return
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT ruleset_id, tcg_id, name, description, min_deck_size, max_deck_size,
                               max_copies_per_card, singleton, allowed_rarities, banned_cards,
                               restricted_cards, starting_life, prize_cards, created_by, created_at
                        FROM custom_rulesets
                        """
                    )
                    for row in cur.fetchall():
                        if row[0] not in self._rulesets:
                            self._rulesets[row[0]] = CustomRuleset(
                                ruleset_id=row[0],
                                tcg_id=row[1],
                                name=row[2],
                                description=row[3] or "",
                                min_deck_size=int(row[4]),
                                max_deck_size=int(row[5]),
                                max_copies_per_card=int(row[6]),
                                singleton=bool(row[7]),
                                allowed_rarities=list(row[8] or []),
                                banned_cards=list(row[9] or []),
                                restricted_cards=dict(row[10] or {}),
                                starting_life=row[11],
                                prize_cards=row[12],
                                created_by=row[13],
                                created_at=row[14].isoformat()
                                if hasattr(row[14], "isoformat")
                                else str(row[14]),
                            )
        except Exception:
            return

    def _persist_room_db(
        self, room: DraftRoom, *, new_picks: list[DraftPickRecord] | None = None
    ) -> None:
        if not self._dsn:
            return
        try:
            import psycopg

            ruleset_ref = (
                room.ruleset_id
                if (room.ruleset_id and not room.ruleset_id.startswith("preset-"))
                else None
            )
            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT status FROM draft_rooms WHERE room_id = %s FOR UPDATE",
                        (room.room_id,),
                    )
                    cur.execute(
                        """
                        INSERT INTO draft_rooms (
                            room_id, tcg_id, mode, status, ruleset_id, host_user_id,
                            max_seats, packs_per_player, pack_size, current_pack_number,
                            pick_number_in_pack, cube_pool, unopened_packs
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb)
                        ON CONFLICT (room_id) DO UPDATE SET
                            status = EXCLUDED.status,
                            current_pack_number = EXCLUDED.current_pack_number,
                            pick_number_in_pack = EXCLUDED.pick_number_in_pack,
                            unopened_packs = EXCLUDED.unopened_packs
                        """,
                        (
                            room.room_id,
                            room.tcg_id,
                            room.mode,
                            room.status,
                            ruleset_ref,
                            room.host_user_id,
                            room.max_seats,
                            room.packs_per_player,
                            room.pack_size,
                            room.current_pack_number,
                            room.pick_number_in_pack,
                            json.dumps(room.cube_pool),
                            json.dumps(room.unopened_packs),
                        ),
                    )
                    for seat in sorted(room.seats, key=lambda s: s.seat_number):
                        cur.execute(
                            """
                            INSERT INTO draft_seats (
                                room_id, seat_number, user_id, is_bot,
                                active_pack, pending_choice, drafted_pool, submitted_deck
                            )
                            VALUES (%s, %s, %s, %s, %s::jsonb, %s, %s::jsonb, %s::jsonb)
                            ON CONFLICT (room_id, seat_number) DO UPDATE SET
                                active_pack = EXCLUDED.active_pack,
                                pending_choice = EXCLUDED.pending_choice,
                                drafted_pool = EXCLUDED.drafted_pool,
                                submitted_deck = EXCLUDED.submitted_deck
                            """,
                            (
                                room.room_id,
                                seat.seat_number,
                                seat.user_id,
                                seat.is_bot,
                                json.dumps(seat.active_pack),
                                seat.pending_choice,
                                json.dumps(seat.drafted_pool),
                                json.dumps(seat.submitted_deck)
                                if seat.submitted_deck is not None
                                else None,
                            ),
                        )
                    for pick in new_picks or []:
                        cur.execute(
                            """
                            INSERT INTO draft_picks (
                                room_id, user_id, seat_number, pack_number, pick_number, card_id
                            )
                            VALUES (%s, %s, %s, %s, %s, %s)
                            """,
                            (
                                pick.room_id,
                                pick.user_id,
                                pick.seat_number,
                                pick.pack_number,
                                pick.pick_number,
                                pick.card_id,
                            ),
                        )
                conn.commit()
        except Exception:
            return