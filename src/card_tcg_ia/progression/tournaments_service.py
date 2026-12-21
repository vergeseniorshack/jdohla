from __future__ import annotations

import hashlib
import inspect
import json
import math
import threading
import uuid
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

from card_tcg_ia.api.infra.idempotency import (
    MAX_BANLIST_ITEMS,
    MAX_DECK_PAYLOAD_CARDS,
    ensure_safe_card_list,
    ensure_safe_string,
)
from card_tcg_ia.progression.draft_service import BASIC_UNLIMITED_CARDS

SupportedTournamentTCG = Literal["duel_monsters", "pokemon", "magic", "generic"]
GuildKind = Literal["clan", "lgs"]
GuildRole = Literal["leader", "officer", "member"]
TournamentStatus = Literal["registration", "swiss", "top_cut", "completed"]
PairingStage = Literal["swiss", "top_cut"]


DEFAULT_TOURNAMENT_DECK_LIMITS: dict[str, tuple[int, int, int]] = {
    "duel_monsters": (40, 60, 3),
    "pokemon": (60, 60, 4),
    "magic": (60, 100, 4),
    "generic": (20, 60, 4),
}


def compute_canonical_deck_hash(tcg_id: str, deck_cards: list[str]) -> str:
    counts = Counter(c.strip() for c in deck_cards if c.strip())
    canonical_payload = {
        "tcg_id": tcg_id.strip().lower(),
        "cards": [[card_id, counts[card_id]] for card_id in sorted(counts.keys())],
    }
    raw = json.dumps(canonical_payload, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def omw_floor_for_tcg(tcg_id: str) -> float:
    return 0.25 if tcg_id.strip().lower() == "pokemon" else 0.33


class GuildMember(BaseModel):
    guild_id: str
    user_id: str
    role: GuildRole = "member"
    joined_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class GuildRecord(BaseModel):
    guild_id: str
    name: str
    tag: str
    kind: GuildKind = "clan"
    primary_tcg_id: SupportedTournamentTCG
    region: str = "GLOBAL"
    description: str = ""
    owner_user_id: str
    members: dict[str, GuildMember] = Field(default_factory=dict)
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class TournamentRegistration(BaseModel):
    tournament_id: str
    user_id: str
    guild_id: str | None = None
    archetype_name: str = "Rogue"
    locked_deck_cards: list[str]
    decklist_hash: str
    dropped: bool = False
    seed_order: int = 0
    registered_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class TournamentPairing(BaseModel):
    pairing_id: str
    tournament_id: str
    round_number: int = Field(ge=1)
    stage: PairingStage = "swiss"
    table_number: int = Field(ge=1)
    player1_user_id: str
    player2_user_id: str | None = None
    is_bye: bool = False
    player1_games: int = 0
    player2_games: int = 0
    draws: int = 0
    winner_user_id: str | None = None
    is_draw: bool = False
    status: Literal["pending", "completed"] = "pending"
    settlement_key: str
    reported_at: str | None = None


class SwissTournament(BaseModel):
    tournament_id: str
    tcg_id: SupportedTournamentTCG
    guild_id: str | None = None
    name: str
    organizer_user_id: str
    format_id: str = "standard"
    status: TournamentStatus = "registration"
    max_players: int = Field(default=32, ge=2, le=512)
    swiss_rounds: int = Field(default=3, ge=1, le=15)
    top_cut_size: int = 0
    current_round: int = 0
    min_deck_size: int = 40
    max_deck_size: int = 60
    max_copies_per_card: int = 3
    banned_cards: list[str] = Field(default_factory=list)
    rotated_cards: list[str] = Field(default_factory=list)
    champion_user_id: str | None = None
    registrations: dict[str, TournamentRegistration] = Field(default_factory=dict)
    pairings: list[TournamentPairing] = Field(default_factory=list)
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class SwissTournamentAndGuildService:
    """
    Motor competitivo Multi-TCG para Clanes / LGS y Torneos Suizos con Decklist Lock,
    serialización concurrente RLock y transacciones atómicas PostgreSQL 17 FOR UPDATE.
    """

    def __init__(self, dsn: str | None = None, world_repo: Any | None = None) -> None:
        self._dsn = dsn
        self._world_repo = world_repo
        self._lock = threading.RLock()
        self._guilds: dict[str, GuildRecord] = {}
        self._guild_tags: dict[str, str] = {}
        self._tournaments: dict[str, SwissTournament] = {}

    # --- Clanes y Tiendas Locales (LGS) ---

    def create_guild(
        self,
        *,
        name: str,
        tag: str,
        kind: GuildKind,
        primary_tcg_id: SupportedTournamentTCG,
        owner_user_id: str,
        region: str = "GLOBAL",
        description: str = "",
    ) -> dict[str, Any]:
        clean_name = ensure_safe_string(name, field_name="name", max_len=120)
        clean_owner = ensure_safe_string(owner_user_id, field_name="owner_user_id", max_len=64)
        clean_region = ensure_safe_string(region, field_name="region", max_len=64).upper() or "GLOBAL"
        clean_desc = ensure_safe_string(description, field_name="description", max_len=400)
        clean_tag = ensure_safe_string(tag, field_name="tag", max_len=12).upper()

        if not (2 <= len(clean_tag) <= 12) or not clean_tag.isalnum():
            raise ValueError("El tag del clan/LGS debe ser alfanumérico de 2 a 12 caracteres.")

        with self._lock:
            if clean_tag in self._guild_tags:
                raise ValueError(f"El tag '{clean_tag}' ya está registrado por otro clan o tienda.")

            guild_id = f"gld-{primary_tcg_id}-{uuid.uuid4().hex[:8]}"
            leader = GuildMember(guild_id=guild_id, user_id=clean_owner, role="leader")
            guild = GuildRecord(
                guild_id=guild_id,
                name=clean_name,
                tag=clean_tag,
                kind=kind,
                primary_tcg_id=primary_tcg_id,
                region=clean_region,
                description=clean_desc,
                owner_user_id=clean_owner,
                members={clean_owner: leader},
            )
            self._guilds[guild_id] = guild
            self._guild_tags[clean_tag] = guild_id
            self._persist_guild_and_member_atomic_db(guild, leader)
            return self.get_guild_summary(guild_id)

    def join_guild(self, guild_id: str, user_id: str) -> dict[str, Any]:
        clean_uid = ensure_safe_string(user_id, field_name="user_id", max_len=64)
        with self._lock:
            guild = self._guilds.get(guild_id)
            if guild is None:
                raise KeyError(f"Clan o LGS '{guild_id}' no encontrado.")
            if clean_uid not in guild.members:
                member = GuildMember(guild_id=guild_id, user_id=clean_uid, role="member")
                guild.members[clean_uid] = member
                self._persist_guild_member_db(member)
            return self.get_guild_summary(guild_id)

    def update_member_role(
        self,
        guild_id: str,
        *,
        acting_user_id: str,
        target_user_id: str,
        new_role: Literal["officer", "member"],
    ) -> dict[str, Any]:
        clean_actor = ensure_safe_string(acting_user_id, field_name="acting_user_id", max_len=64)
        clean_target = ensure_safe_string(target_user_id, field_name="target_user_id", max_len=64)

        with self._lock:
            guild = self._guilds.get(guild_id)
            if guild is None:
                raise KeyError(f"Clan o LGS '{guild_id}' no encontrado.")
            actor = guild.members.get(clean_actor)
            if actor is None or actor.role != "leader":
                raise ValueError("Solo el líder del clan o LGS puede cambiar rangos internos.")
            target = guild.members.get(clean_target)
            if target is None:
                raise KeyError(f"El usuario '{clean_target}' no pertenece al clan/LGS.")
            if target.role == "leader":
                raise ValueError("No se puede degradar al propietario fundador del clan/LGS.")

            target.role = new_role
            self._persist_guild_member_db(target)
            return self.get_guild_summary(guild_id)

    def list_guilds(
        self,
        *,
        kind: str | None = None,
        tcg_id: str | None = None,
    ) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._guilds.values())
            if kind:
                k = kind.strip().lower()
                items = [g for g in items if g.kind == k]
            if tcg_id:
                t = tcg_id.strip().lower()
                items = [g for g in items if g.primary_tcg_id == t]
            return [
                self.get_guild_summary(g.guild_id)
                for g in sorted(items, key=lambda x: x.created_at)
            ]

    def get_guild_summary(self, guild_id: str) -> dict[str, Any]:
        with self._lock:
            guild = self._guilds.get(guild_id)
            if guild is None:
                raise KeyError(f"Clan o LGS '{guild_id}' no encontrado.")

            hosted_count = 0
            championships = 0
            member_match_wins = 0
            member_ids = set(guild.members.keys())

            for trn in self._tournaments.values():
                if trn.guild_id == guild_id:
                    hosted_count += 1
                if trn.champion_user_id and trn.champion_user_id in member_ids:
                    championships += 1
                for p in trn.pairings:
                    if p.status == "completed" and not p.is_bye and p.winner_user_id in member_ids:
                        member_match_wins += 1

            return {
                "guild_id": guild.guild_id,
                "name": guild.name,
                "tag": guild.tag,
                "kind": guild.kind,
                "primary_tcg_id": guild.primary_tcg_id,
                "region": guild.region,
                "description": guild.description,
                "owner_user_id": guild.owner_user_id,
                "member_count": len(guild.members),
                "members": [m.model_dump() for m in guild.members.values()],
                "competitive_stats": {
                    "hosted_tournaments": hosted_count,
                    "championships_won": championships,
                    "member_match_wins": member_match_wins,
                },
                "created_at": guild.created_at,
            }

    # --- Torneos Suizos + Decklist Lock ---

    def create_tournament(
        self,
        *,
        tcg_id: SupportedTournamentTCG,
        name: str,
        organizer_user_id: str,
        guild_id: str | None = None,
        format_id: str = "standard",
        max_players: int = 32,
        swiss_rounds: int | None = None,
        top_cut_size: int = 0,
        min_deck_size: int | None = None,
        max_deck_size: int | None = None,
        max_copies_per_card: int | None = None,
        banned_cards: list[str] | None = None,
        rotated_cards: list[str] | None = None,
    ) -> SwissTournament:
        clean_name = ensure_safe_string(name, field_name="name", max_len=140)
        clean_org = ensure_safe_string(
            organizer_user_id, field_name="organizer_user_id", max_len=64
        )
        clean_fmt = ensure_safe_string(format_id, field_name="format_id", max_len=64).lower()
        clean_banned = ensure_safe_card_list(
            banned_cards or [], field_name="banned_cards", max_items=MAX_BANLIST_ITEMS
        )
        clean_rotated = ensure_safe_card_list(
            rotated_cards or [], field_name="rotated_cards", max_items=MAX_BANLIST_ITEMS
        )

        with self._lock:
            if guild_id is not None and guild_id not in self._guilds:
                raise KeyError(f"Clan o LGS '{guild_id}' no encontrado.")
            if top_cut_size not in {0, 2, 4, 8}:
                raise ValueError("top_cut_size debe ser 0, 2, 4 u 8.")

            def_min, def_max, def_copies = DEFAULT_TOURNAMENT_DECK_LIMITS[tcg_id]
            eff_min = min_deck_size if min_deck_size is not None else def_min
            eff_max = max_deck_size if max_deck_size is not None else def_max
            eff_copies = max_copies_per_card if max_copies_per_card is not None else def_copies
            if eff_max < eff_min:
                raise ValueError("max_deck_size no puede ser menor que min_deck_size.")
            if eff_max > MAX_DECK_PAYLOAD_CARDS:
                raise ValueError(
                    f"max_deck_size no puede exceder el tope de seguridad ({MAX_DECK_PAYLOAD_CARDS})."
                )

            eff_rounds = (
                swiss_rounds
                if swiss_rounds is not None
                else max(1, math.ceil(math.log2(max_players)))
            )

            trn = SwissTournament(
                tournament_id=f"trn-{tcg_id}-{uuid.uuid4().hex[:8]}",
                tcg_id=tcg_id,
                guild_id=guild_id,
                name=clean_name,
                organizer_user_id=clean_org,
                format_id=clean_fmt,
                status="registration",
                max_players=max_players,
                swiss_rounds=eff_rounds,
                top_cut_size=top_cut_size,
                min_deck_size=eff_min,
                max_deck_size=eff_max,
                max_copies_per_card=eff_copies,
                banned_cards=clean_banned,
                rotated_cards=clean_rotated,
            )
            self._tournaments[trn.tournament_id] = trn
            self._persist_tournament_db(trn)
            return trn

    def register_player_with_deck_lock(
        self,
        tournament_id: str,
        *,
        user_id: str,
        deck_cards: list[str],
        archetype_name: str = "Rogue",
        guild_id: str | None = None,
    ) -> dict[str, Any]:
        clean_uid = ensure_safe_string(user_id, field_name="user_id", max_len=64)
        clean_arch = ensure_safe_string(
            archetype_name, field_name="archetype_name", max_len=120
        ) or "Rogue"
        clean_deck = ensure_safe_card_list(
            deck_cards, field_name="deck_cards", max_items=MAX_DECK_PAYLOAD_CARDS
        )

        with self._lock:
            trn = self._get_tournament_or_raise(tournament_id)
            if trn.status != "registration":
                raise ValueError(
                    f"Decklist Lock activo: no se pueden registrar ni alterar mazos en estado '{trn.status}'."
                )
            if clean_uid not in trn.registrations and len(trn.registrations) >= trn.max_players:
                raise ValueError("El torneo ya alcanzó su cupo máximo de jugadores.")
            if guild_id is not None and guild_id not in self._guilds:
                raise KeyError(f"Clan o LGS '{guild_id}' no encontrado.")

            legality = self._validate_tournament_deck_legality(trn, clean_deck)
            if not legality["is_legal"]:
                return legality

            inferred_guild_id = guild_id
            if inferred_guild_id is None:
                for g in self._guilds.values():
                    if clean_uid in g.members:
                        inferred_guild_id = g.guild_id
                        break

            deck_hash = compute_canonical_deck_hash(trn.tcg_id, clean_deck)
            existing = trn.registrations.get(clean_uid)
            seed_order = (
                existing.seed_order if existing is not None else len(trn.registrations) + 1
            )

            reg = TournamentRegistration(
                tournament_id=tournament_id,
                user_id=clean_uid,
                guild_id=inferred_guild_id,
                archetype_name=clean_arch,
                locked_deck_cards=list(clean_deck),
                decklist_hash=deck_hash,
                seed_order=seed_order,
            )
            trn.registrations[clean_uid] = reg
            self._persist_registration_db(reg)

            return {
                "is_legal": True,
                "tournament_id": tournament_id,
                "user_id": clean_uid,
                "archetype_name": reg.archetype_name,
                "decklist_hash": deck_hash,
                "locked_card_count": len(clean_deck),
                "violations": [],
            }

    def verify_locked_deck_for_match(
        self,
        tournament_id: str,
        *,
        user_id: str,
        presented_deck_cards: list[str],
    ) -> dict[str, Any]:
        clean_uid = ensure_safe_string(user_id, field_name="user_id", max_len=64)
        clean_presented = ensure_safe_card_list(
            presented_deck_cards,
            field_name="presented_deck_cards",
            max_items=MAX_DECK_PAYLOAD_CARDS,
        )

        with self._lock:
            trn = self._get_tournament_or_raise(tournament_id)
            reg = trn.registrations.get(clean_uid)
            if reg is None:
                raise KeyError(f"El jugador '{clean_uid}' no está inscrito en el torneo.")

            presented_hash = compute_canonical_deck_hash(trn.tcg_id, clean_presented)
            matches = presented_hash == reg.decklist_hash
            return {
                "verified": matches,
                "tournament_id": tournament_id,
                "user_id": clean_uid,
                "expected_hash": reg.decklist_hash,
                "presented_hash": presented_hash,
                "status": "locked_match" if matches else "decklist_tampered",
            }

    def drop_player(self, tournament_id: str, user_id: str) -> dict[str, Any]:
        clean_uid = ensure_safe_string(user_id, field_name="user_id", max_len=64)
        with self._lock:
            trn = self._get_tournament_or_raise(tournament_id)
            reg = trn.registrations.get(clean_uid)
            if reg is None:
                raise KeyError(f"El jugador '{clean_uid}' no está inscrito en el torneo.")
            reg.dropped = True
            self._persist_registration_db(reg)
            return {"tournament_id": tournament_id, "user_id": clean_uid, "dropped": True}

    def start_or_advance_round(self, tournament_id: str) -> dict[str, Any]:
        with self._lock:
            trn = self._get_tournament_or_raise(tournament_id)

            if trn.status == "completed":
                raise ValueError("El torneo ya ha finalizado y tiene campeón coronado.")

            pending = [
                p
                for p in trn.pairings
                if p.round_number == trn.current_round and p.status == "pending"
            ]
            if pending:
                raise ValueError(
                    f"Aún quedan {len(pending)} mesa(s) pendientes por reportar en la ronda {trn.current_round}."
                )

            if trn.status == "registration":
                active_players = [r for r in trn.registrations.values() if not r.dropped]
                if len(active_players) < 2:
                    raise ValueError(
                        "Se necesitan al menos 2 jugadores inscritos con mazo válido para iniciar."
                    )
                if trn.top_cut_size > 0 and len(active_players) < trn.top_cut_size:
                    raise ValueError(
                        f"Inscritos insuficientes ({len(active_players)}) para un Top Cut de {trn.top_cut_size}."
                    )
                trn.status = "swiss"
                trn.current_round = 1
                new_pairings = self._generate_swiss_round_pairings(trn, round_number=1)
            elif trn.status == "swiss":
                if trn.current_round < trn.swiss_rounds:
                    trn.current_round += 1
                    new_pairings = self._generate_swiss_round_pairings(
                        trn, round_number=trn.current_round
                    )
                else:
                    if trn.top_cut_size == 0:
                        trn.status = "completed"
                        standings = self.compute_standings(tournament_id)
                        trn.champion_user_id = standings[0]["user_id"] if standings else None
                        self._persist_tournament_and_pairings_atomic_db(trn, [])
                        return {
                            "tournament_id": trn.tournament_id,
                            "status": trn.status,
                            "current_round": trn.current_round,
                            "champion_user_id": trn.champion_user_id,
                            "pairings": [],
                        }
                    trn.status = "top_cut"
                    trn.current_round += 1
                    new_pairings = self._generate_initial_top_cut_pairings(
                        trn, round_number=trn.current_round
                    )
            else:
                last_round_pairings = sorted(
                    [p for p in trn.pairings if p.round_number == trn.current_round],
                    key=lambda x: x.table_number,
                )
                if len(last_round_pairings) == 1:
                    final_match = last_round_pairings[0]
                    if not final_match.winner_user_id:
                        raise ValueError("La final de Top Cut requiere un ganador definido.")
                    trn.status = "completed"
                    trn.champion_user_id = final_match.winner_user_id
                    self._persist_tournament_and_pairings_atomic_db(trn, [])
                    return {
                        "tournament_id": trn.tournament_id,
                        "status": trn.status,
                        "current_round": trn.current_round,
                        "champion_user_id": trn.champion_user_id,
                        "pairings": [],
                    }

                winners: list[str] = []
                for m in last_round_pairings:
                    if not m.winner_user_id:
                        raise ValueError(
                            f"La mesa {m.table_number} de eliminación directa no puede terminar empatada."
                        )
                    winners.append(m.winner_user_id)

                trn.current_round += 1
                new_pairings = []
                for idx in range(0, len(winners), 2):
                    table_num = (idx // 2) + 1
                    pid = f"pair-{trn.tournament_id[-6:]}-r{trn.current_round}-t{table_num}"
                    pairing = TournamentPairing(
                        pairing_id=pid,
                        tournament_id=trn.tournament_id,
                        round_number=trn.current_round,
                        stage="top_cut",
                        table_number=table_num,
                        player1_user_id=winners[idx],
                        player2_user_id=winners[idx + 1],
                        settlement_key=f"trn:{trn.tournament_id}:r{trn.current_round}:t{table_num}",
                    )
                    new_pairings.append(pairing)

            trn.pairings.extend(new_pairings)
            self._persist_tournament_and_pairings_atomic_db(trn, new_pairings)

            return {
                "tournament_id": trn.tournament_id,
                "status": trn.status,
                "current_round": trn.current_round,
                "stage": trn.status,
                "pairings": [p.model_dump() for p in new_pairings],
            }

    def report_match_result_idempotent(
        self,
        tournament_id: str,
        pairing_id: str,
        *,
        player1_games: int,
        player2_games: int,
        draws: int = 0,
    ) -> dict[str, Any]:
        with self._lock:
            trn = self._get_tournament_or_raise(tournament_id)
            pairing = next((p for p in trn.pairings if p.pairing_id == pairing_id), None)
            if pairing is None:
                raise KeyError(
                    f"Mesa/pairing '{pairing_id}' no encontrada en '{tournament_id}'."
                )
            if pairing.is_bye:
                return {
                    "idempotent_replay": True,
                    "settlement_key": pairing.settlement_key,
                    "pairing": pairing.model_dump(),
                    "tournament_status": trn.status,
                    "champion_user_id": trn.champion_user_id,
                }

            if pairing.status == "completed":
                if (
                    pairing.player1_games == player1_games
                    and pairing.player2_games == player2_games
                    and pairing.draws == draws
                ):
                    return {
                        "idempotent_replay": True,
                        "settlement_key": pairing.settlement_key,
                        "pairing": pairing.model_dump(),
                        "tournament_status": trn.status,
                        "champion_user_id": trn.champion_user_id,
                    }
                raise ValueError(
                    f"Conflicto de liquidación en '{pairing_id}': la partida ya fue cerrada "
                    f"como {pairing.player1_games}-{pairing.player2_games}-{pairing.draws}."
                )

            if pairing.stage == "top_cut" and player1_games == player2_games:
                raise ValueError(
                    "Las partidas de eliminación directa (Top Cut) no admiten empate."
                )

            if player1_games > player2_games:
                winner = pairing.player1_user_id
                is_draw = False
            elif player2_games > player1_games:
                winner = pairing.player2_user_id
                is_draw = False
            else:
                winner = None
                is_draw = True

            pairing.player1_games = player1_games
            pairing.player2_games = player2_games
            pairing.draws = draws
            pairing.winner_user_id = winner
            pairing.is_draw = is_draw
            pairing.status = "completed"
            pairing.reported_at = datetime.now(timezone.utc).isoformat()

            round_pairings = [
                p for p in trn.pairings if p.round_number == trn.current_round
            ]
            all_round_done = all(p.status == "completed" for p in round_pairings)
            if all_round_done:
                if (
                    trn.status == "top_cut"
                    and len(round_pairings) == 1
                    and round_pairings[0].winner_user_id
                ):
                    trn.status = "completed"
                    trn.champion_user_id = round_pairings[0].winner_user_id
                elif (
                    trn.status == "swiss"
                    and trn.current_round >= trn.swiss_rounds
                    and trn.top_cut_size == 0
                ):
                    trn.status = "completed"
                    standings = self.compute_standings(tournament_id)
                    trn.champion_user_id = standings[0]["user_id"] if standings else None

            self._persist_tournament_and_pairings_atomic_db(trn, [pairing])
            self._bridge_world_settlement_best_effort(trn, pairing)

            return {
                "idempotent_replay": False,
                "settlement_key": pairing.settlement_key,
                "pairing": pairing.model_dump(),
                "tournament_status": trn.status,
                "champion_user_id": trn.champion_user_id,
            }

    def compute_standings(self, tournament_id: str) -> list[dict[str, Any]]:
        with self._lock:
            trn = self._get_tournament_or_raise(tournament_id)
            floor_val = omw_floor_for_tcg(trn.tcg_id)

            swiss_completed = [
                p for p in trn.pairings if p.stage == "swiss" and p.status == "completed"
            ]

            match_pts: dict[str, int] = {uid: 0 for uid in trn.registrations}
            non_bye_pts: dict[str, int] = {uid: 0 for uid in trn.registrations}
            non_bye_matches: dict[str, int] = {uid: 0 for uid in trn.registrations}
            wins_map: dict[str, int] = {uid: 0 for uid in trn.registrations}
            losses_map: dict[str, int] = {uid: 0 for uid in trn.registrations}
            draws_map: dict[str, int] = {uid: 0 for uid in trn.registrations}
            byes_map: dict[str, int] = {uid: 0 for uid in trn.registrations}
            opponents_map: dict[str, list[str]] = {uid: [] for uid in trn.registrations}
            game_pts_map: dict[str, int] = {uid: 0 for uid in trn.registrations}
            games_played_map: dict[str, int] = {uid: 0 for uid in trn.registrations}

            for p in swiss_completed:
                u1 = p.player1_user_id
                u2 = p.player2_user_id
                if p.is_bye or u2 is None:
                    match_pts[u1] += 3
                    wins_map[u1] += 1
                    byes_map[u1] += 1
                    game_pts_map[u1] += 6
                    games_played_map[u1] += 2
                    continue

                opponents_map[u1].append(u2)
                opponents_map[u2].append(u1)
                non_bye_matches[u1] += 1
                non_bye_matches[u2] += 1

                total_g = p.player1_games + p.player2_games + p.draws
                if total_g > 0:
                    games_played_map[u1] += total_g
                    games_played_map[u2] += total_g
                    game_pts_map[u1] += (p.player1_games * 3) + p.draws
                    game_pts_map[u2] += (p.player2_games * 3) + p.draws

                if p.is_draw or p.winner_user_id is None:
                    match_pts[u1] += 1
                    match_pts[u2] += 1
                    non_bye_pts[u1] += 1
                    non_bye_pts[u2] += 1
                    draws_map[u1] += 1
                    draws_map[u2] += 1
                elif p.winner_user_id == u1:
                    match_pts[u1] += 3
                    non_bye_pts[u1] += 3
                    wins_map[u1] += 1
                    losses_map[u2] += 1
                else:
                    match_pts[u2] += 3
                    non_bye_pts[u2] += 3
                    wins_map[u2] += 1
                    losses_map[u1] += 1

            def _contrib_mw(uid: str) -> float:
                cnt = non_bye_matches[uid]
                if cnt == 0:
                    return floor_val
                return max(floor_val, non_bye_pts[uid] / (3.0 * cnt))

            def _raw_gw(uid: str) -> float:
                gp = games_played_map[uid]
                if gp == 0:
                    return 0.0
                return game_pts_map[uid] / (3.0 * gp)

            def _contrib_gw(uid: str) -> float:
                gp = games_played_map[uid]
                if gp == 0:
                    return floor_val
                return max(floor_val, _raw_gw(uid))

            rows: list[dict[str, Any]] = []
            for uid, reg in trn.registrations.items():
                opps = opponents_map[uid]
                omw = (sum(_contrib_mw(o) for o in opps) / len(opps)) if opps else floor_val
                gw = _raw_gw(uid)
                ogw = (sum(_contrib_gw(o) for o in opps) / len(opps)) if opps else floor_val

                rows.append(
                    {
                        "user_id": uid,
                        "guild_id": reg.guild_id,
                        "archetype_name": reg.archetype_name,
                        "decklist_hash": reg.decklist_hash,
                        "dropped": reg.dropped,
                        "match_points": match_pts[uid],
                        "record": f"{wins_map[uid]}-{losses_map[uid]}-{draws_map[uid]}",
                        "wins": wins_map[uid],
                        "losses": losses_map[uid],
                        "draws": draws_map[uid],
                        "byes": byes_map[uid],
                        "omw_pct": round(omw, 4),
                        "gw_pct": round(gw, 4),
                        "ogw_pct": round(ogw, 4),
                        "_seed": reg.seed_order,
                    }
                )

            rows.sort(
                key=lambda r: (
                    -r["match_points"],
                    -r["omw_pct"],
                    -r["gw_pct"],
                    -r["ogw_pct"],
                    r["_seed"],
                )
            )
            for idx, r in enumerate(rows, start=1):
                r["rank"] = idx
                r.pop("_seed", None)
            return rows

    def get_metagame_report(self, tournament_id: str) -> dict[str, Any]:
        with self._lock:
            trn = self._get_tournament_or_raise(tournament_id)
            total_players = len(trn.registrations)
            standings = self.compute_standings(tournament_id)
            top_cut_users: set[str] = set()
            if trn.top_cut_size > 0:
                top_cut_users = {row["user_id"] for row in standings[: trn.top_cut_size]}

            arch_counts: Counter[str] = Counter()
            arch_top_cut: Counter[str] = Counter()
            card_presence: Counter[str] = Counter()

            for uid, reg in trn.registrations.items():
                arch_counts[reg.archetype_name] += 1
                if uid in top_cut_users:
                    arch_top_cut[reg.archetype_name] += 1
                for cid in set(reg.locked_deck_cards):
                    card_presence[cid] += 1

            breakdown: list[dict[str, Any]] = []
            for arch, count in arch_counts.most_common():
                share = (
                    round((count / total_players) * 100.0, 2) if total_players > 0 else 0.0
                )
                tc_hits = arch_top_cut[arch]
                conversion = round((tc_hits / count) * 100.0, 2) if count > 0 else 0.0
                breakdown.append(
                    {
                        "archetype_name": arch,
                        "pilots": count,
                        "meta_share_pct": share,
                        "top_cut_pilots": tc_hits,
                        "top_cut_conversion_pct": conversion,
                    }
                )

            top_staples = [
                {
                    "card_id": cid,
                    "decks_including": cnt,
                    "inclusion_rate_pct": round((cnt / total_players) * 100.0, 2)
                    if total_players
                    else 0.0,
                }
                for cid, cnt in card_presence.most_common(10)
            ]

            return {
                "tournament_id": trn.tournament_id,
                "tcg_id": trn.tcg_id,
                "status": trn.status,
                "total_registered_decks": total_players,
                "champion_user_id": trn.champion_user_id,
                "archetype_breakdown": breakdown,
                "top_staple_cards": top_staples,
            }

    def get_tournament_overview(self, tournament_id: str) -> dict[str, Any]:
        with self._lock:
            trn = self._get_tournament_or_raise(tournament_id)
            return {
                "tournament_id": trn.tournament_id,
                "tcg_id": trn.tcg_id,
                "guild_id": trn.guild_id,
                "name": trn.name,
                "organizer_user_id": trn.organizer_user_id,
                "format_id": trn.format_id,
                "status": trn.status,
                "max_players": trn.max_players,
                "registered_players": len(trn.registrations),
                "swiss_rounds": trn.swiss_rounds,
                "top_cut_size": trn.top_cut_size,
                "current_round": trn.current_round,
                "omw_floor": omw_floor_for_tcg(trn.tcg_id),
                "champion_user_id": trn.champion_user_id,
                "pairings": [p.model_dump() for p in trn.pairings],
                "created_at": trn.created_at,
            }

    # --- Helpers internos ---

    def _get_tournament_or_raise(self, tournament_id: str) -> SwissTournament:
        trn = self._tournaments.get(tournament_id)
        if trn is None:
            raise KeyError(f"Torneo '{tournament_id}' no encontrado.")
        return trn

    def _validate_tournament_deck_legality(
        self,
        trn: SwissTournament,
        deck_cards: list[str],
    ) -> dict[str, Any]:
        violations: list[str] = []
        total = len(deck_cards)

        if total < trn.min_deck_size:
            violations.append(
                f"El mazo tiene {total} cartas; el mínimo del torneo es {trn.min_deck_size}."
            )
        if total > trn.max_deck_size:
            violations.append(
                f"El mazo tiene {total} cartas; el máximo del torneo es {trn.max_deck_size}."
            )

        banned_set = {c.lower() for c in trn.banned_cards}
        rotated_set = {c.lower() for c in trn.rotated_cards}
        unlimited_basics = BASIC_UNLIMITED_CARDS.get(trn.tcg_id, set())

        counts = Counter(deck_cards)
        for card_id, qty in counts.items():
            norm = card_id.strip().lower()
            if norm in banned_set:
                violations.append(f"Carta prohibida (banned) detectada: '{card_id}'.")
            if norm in rotated_set:
                violations.append(f"Carta fuera de rotación (rotated) detectada: '{card_id}'.")
            if norm not in unlimited_basics and qty > trn.max_copies_per_card:
                violations.append(
                    f"La carta '{card_id}' tiene {qty} copias (máximo permitido: {trn.max_copies_per_card})."
                )

        return {
            "is_legal": len(violations) == 0,
            "tournament_id": trn.tournament_id,
            "tcg_id": trn.tcg_id,
            "total_cards": total,
            "violations": violations,
        }

    def _generate_swiss_round_pairings(
        self,
        trn: SwissTournament,
        *,
        round_number: int,
    ) -> list[TournamentPairing]:
        standings = self.compute_standings(trn.tournament_id)
        active_order = [r["user_id"] for r in standings if not r["dropped"]]
        if len(active_order) < 2:
            raise ValueError(
                "No quedan suficientes jugadores activos para emparejar una nueva ronda."
            )

        played_pairs: set[frozenset[str]] = set()
        prior_byes: set[str] = set()
        for p in trn.pairings:
            if p.stage != "swiss":
                continue
            if p.is_bye or p.player2_user_id is None:
                prior_byes.add(p.player1_user_id)
            else:
                played_pairs.add(frozenset((p.player1_user_id, p.player2_user_id)))

        bye_recipient: str | None = None
        pool = list(active_order)
        if len(pool) % 2 == 1:
            for candidate in reversed(pool):
                if candidate not in prior_byes:
                    bye_recipient = candidate
                    break
            if bye_recipient is None:
                bye_recipient = pool[-1]
            pool.remove(bye_recipient)

        matched_tuples = self._solve_swiss_pairs(pool, played_pairs, allow_rematches=False)
        if matched_tuples is None:
            matched_tuples = (
                self._solve_swiss_pairs(pool, played_pairs, allow_rematches=True) or []
            )

        new_pairings: list[TournamentPairing] = []
        table_num = 1
        for u1, u2 in matched_tuples:
            pid = f"pair-{trn.tournament_id[-6:]}-r{round_number}-t{table_num}"
            new_pairings.append(
                TournamentPairing(
                    pairing_id=pid,
                    tournament_id=trn.tournament_id,
                    round_number=round_number,
                    stage="swiss",
                    table_number=table_num,
                    player1_user_id=u1,
                    player2_user_id=u2,
                    settlement_key=f"trn:{trn.tournament_id}:r{round_number}:t{table_num}",
                )
            )
            table_num += 1

        if bye_recipient is not None:
            pid = f"pair-{trn.tournament_id[-6:]}-r{round_number}-bye"
            new_pairings.append(
                TournamentPairing(
                    pairing_id=pid,
                    tournament_id=trn.tournament_id,
                    round_number=round_number,
                    stage="swiss",
                    table_number=table_num,
                    player1_user_id=bye_recipient,
                    player2_user_id=None,
                    is_bye=True,
                    player1_games=2,
                    player2_games=0,
                    winner_user_id=bye_recipient,
                    status="completed",
                    settlement_key=f"trn:{trn.tournament_id}:r{round_number}:bye:{bye_recipient}",
                    reported_at=datetime.now(timezone.utc).isoformat(),
                )
            )

        return new_pairings

    def _solve_swiss_pairs(
        self,
        ordered_players: list[str],
        played_pairs: set[frozenset[str]],
        *,
        allow_rematches: bool,
    ) -> list[tuple[str, str]] | None:
        if not ordered_players:
            return []
        first = ordered_players[0]
        for idx in range(1, len(ordered_players)):
            partner = ordered_players[idx]
            if not allow_rematches and frozenset((first, partner)) in played_pairs:
                continue
            remaining = ordered_players[1:idx] + ordered_players[idx + 1 :]
            rest_solution = self._solve_swiss_pairs(
                remaining, played_pairs, allow_rematches=allow_rematches
            )
            if rest_solution is not None:
                return [(first, partner)] + rest_solution
        return None

    def _generate_initial_top_cut_pairings(
        self,
        trn: SwissTournament,
        *,
        round_number: int,
    ) -> list[TournamentPairing]:
        standings = [
            r["user_id"]
            for r in self.compute_standings(trn.tournament_id)
            if not r["dropped"]
        ]
        seeds = standings[: trn.top_cut_size]
        if len(seeds) < trn.top_cut_size:
            raise ValueError(
                "No hay suficientes jugadores activos para armar el cuadro de Top Cut."
            )

        if trn.top_cut_size == 2:
            bracket_pairs = [(seeds[0], seeds[1])]
        elif trn.top_cut_size == 4:
            bracket_pairs = [(seeds[0], seeds[3]), (seeds[1], seeds[2])]
        else:
            bracket_pairs = [
                (seeds[0], seeds[7]),
                (seeds[3], seeds[4]),
                (seeds[1], seeds[6]),
                (seeds[2], seeds[5]),
            ]

        pairings: list[TournamentPairing] = []
        for idx, (u1, u2) in enumerate(bracket_pairs, start=1):
            pid = f"pair-{trn.tournament_id[-6:]}-r{round_number}-tc{idx}"
            pairings.append(
                TournamentPairing(
                    pairing_id=pid,
                    tournament_id=trn.tournament_id,
                    round_number=round_number,
                    stage="top_cut",
                    table_number=idx,
                    player1_user_id=u1,
                    player2_user_id=u2,
                    settlement_key=f"trn:{trn.tournament_id}:r{round_number}:tc{idx}",
                )
            )
        return pairings

    def _bridge_world_settlement_best_effort(
        self,
        trn: SwissTournament,
        pairing: TournamentPairing,
    ) -> None:
        if self._world_repo is None or not pairing.winner_user_id:
            return
        fn = getattr(self._world_repo, "record_settlement_idempotent", None)
        if not callable(fn):
            return
        try:
            sig = inspect.signature(fn)
            candidate_kwargs: dict[str, Any] = {
                "settlement_id": pairing.settlement_key,
                "idempotency_key": pairing.settlement_key,
                "match_id": pairing.pairing_id,
                "tcg_id": trn.tcg_id,
                "user_id": pairing.winner_user_id,
                "winner_user_id": pairing.winner_user_id,
                "format_id": trn.format_id,
                "ruleset_version": "swiss-v1",
                "session_game_id": pairing.pairing_id,
            }
            accepted = {k: v for k, v in candidate_kwargs.items() if k in sig.parameters}
            if accepted:
                fn(**accepted)
        except Exception:
            return

    # --- Transacciones atómicas PostgreSQL 17 con SELECT ... FOR UPDATE ---

    def _persist_guild_and_member_atomic_db(
        self, guild: GuildRecord, leader: GuildMember
    ) -> None:
        if not self._dsn:
            return
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO tcg_guilds (
                            guild_id, name, tag, kind, primary_tcg_id, region, description, owner_user_id
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (guild_id) DO NOTHING
                        """,
                        (
                            guild.guild_id,
                            guild.name,
                            guild.tag,
                            guild.kind,
                            guild.primary_tcg_id,
                            guild.region,
                            guild.description,
                            guild.owner_user_id,
                        ),
                    )
                    cur.execute(
                        """
                        INSERT INTO tcg_guild_members (guild_id, user_id, role)
                        VALUES (%s, %s, %s)
                        ON CONFLICT (guild_id, user_id) DO UPDATE SET
                            role = EXCLUDED.role
                        """,
                        (leader.guild_id, leader.user_id, leader.role),
                    )
                conn.commit()
        except Exception:
            return

    def _persist_guild_member_db(self, member: GuildMember) -> None:
        if not self._dsn:
            return
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO tcg_guild_members (guild_id, user_id, role)
                        VALUES (%s, %s, %s)
                        ON CONFLICT (guild_id, user_id) DO UPDATE SET
                            role = EXCLUDED.role
                        """,
                        (member.guild_id, member.user_id, member.role),
                    )
                conn.commit()
        except Exception:
            return

    def _persist_tournament_db(self, trn: SwissTournament) -> None:
        self._persist_tournament_and_pairings_atomic_db(trn, [])

    def _persist_tournament_and_pairings_atomic_db(
        self, trn: SwissTournament, pairings: list[TournamentPairing]
    ) -> None:
        if not self._dsn:
            return
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT status FROM swiss_tournaments WHERE tournament_id = %s FOR UPDATE",
                        (trn.tournament_id,),
                    )
                    cur.execute(
                        """
                        INSERT INTO swiss_tournaments (
                            tournament_id, tcg_id, guild_id, name, organizer_user_id, format_id,
                            status, max_players, swiss_rounds, top_cut_size, current_round,
                            min_deck_size, max_deck_size, max_copies_per_card,
                            banned_cards, rotated_cards, champion_user_id
                        )
                        VALUES (
                            %s, %s, %s, %s, %s, %s,
                            %s, %s, %s, %s, %s,
                            %s, %s, %s,
                            %s::jsonb, %s::jsonb, %s
                        )
                        ON CONFLICT (tournament_id) DO UPDATE SET
                            status = EXCLUDED.status,
                            current_round = EXCLUDED.current_round,
                            champion_user_id = EXCLUDED.champion_user_id
                        """,
                        (
                            trn.tournament_id,
                            trn.tcg_id,
                            trn.guild_id,
                            trn.name,
                            trn.organizer_user_id,
                            trn.format_id,
                            trn.status,
                            trn.max_players,
                            trn.swiss_rounds,
                            trn.top_cut_size,
                            trn.current_round,
                            trn.min_deck_size,
                            trn.max_deck_size,
                            trn.max_copies_per_card,
                            json.dumps(trn.banned_cards),
                            json.dumps(trn.rotated_cards),
                            trn.champion_user_id,
                        ),
                    )
                    for pairing in sorted(pairings, key=lambda p: p.pairing_id):
                        cur.execute(
                            "SELECT status FROM tournament_pairings WHERE pairing_id = %s FOR UPDATE",
                            (pairing.pairing_id,),
                        )
                        cur.execute(
                            """
                            INSERT INTO tournament_pairings (
                                pairing_id, tournament_id, round_number, stage, table_number,
                                player1_user_id, player2_user_id, is_bye,
                                player1_games, player2_games, draws,
                                winner_user_id, is_draw, status, settlement_key, reported_at
                            )
                            VALUES (
                                %s, %s, %s, %s, %s,
                                %s, %s, %s,
                                %s, %s, %s,
                                %s, %s, %s, %s, %s
                            )
                            ON CONFLICT (pairing_id) DO UPDATE SET
                                player1_games = EXCLUDED.player1_games,
                                player2_games = EXCLUDED.player2_games,
                                draws = EXCLUDED.draws,
                                winner_user_id = EXCLUDED.winner_user_id,
                                is_draw = EXCLUDED.is_draw,
                                status = EXCLUDED.status,
                                reported_at = EXCLUDED.reported_at
                            """,
                            (
                                pairing.pairing_id,
                                pairing.tournament_id,
                                pairing.round_number,
                                pairing.stage,
                                pairing.table_number,
                                pairing.player1_user_id,
                                pairing.player2_user_id,
                                pairing.is_bye,
                                pairing.player1_games,
                                pairing.player2_games,
                                pairing.draws,
                                pairing.winner_user_id,
                                pairing.is_draw,
                                pairing.status,
                                pairing.settlement_key,
                                pairing.reported_at,
                            ),
                        )
                conn.commit()
        except Exception:
            return

    def _persist_registration_db(self, reg: TournamentRegistration) -> None:
        if not self._dsn:
            return
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT status FROM swiss_tournaments WHERE tournament_id = %s FOR UPDATE",
                        (reg.tournament_id,),
                    )
                    cur.execute(
                        """
                        INSERT INTO tournament_registrations (
                            tournament_id, user_id, guild_id, archetype_name,
                            locked_deck_cards, decklist_hash, dropped
                        )
                        VALUES (%s, %s, %s, %s, %s::jsonb, %s, %s)
                        ON CONFLICT (tournament_id, user_id) DO UPDATE SET
                            archetype_name = EXCLUDED.archetype_name,
                            locked_deck_cards = EXCLUDED.locked_deck_cards,
                            decklist_hash = EXCLUDED.decklist_hash,
                            dropped = EXCLUDED.dropped
                        """,
                        (
                            reg.tournament_id,
                            reg.user_id,
                            reg.guild_id,
                            reg.archetype_name,
                            json.dumps(reg.locked_deck_cards),
                            reg.decklist_hash,
                            reg.dropped,
                        ),
                    )
                conn.commit()
        except Exception:
            return