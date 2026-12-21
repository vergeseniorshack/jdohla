# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
﻿from __future__ import annotations

from uuid import uuid4

from card_tcg_ia.progression.ygo.models import (
    CompleteRoomDuelRequest,
    DuelAssessmentRequest,
    GateChallengeRequest,
    GateLevel,
    MatchmakingEnqueueRequest,
    MatchmakingQueueResponse,
    YgoDuelFormat,
    YgoDuelRoom,
    YgoRankedProfile,
)
from card_tcg_ia.progression.ygo.ygo_assessment import YgoAssessmentAndTrophyEngine
from card_tcg_ia.progression.ygo.ygo_service import YgoProgressionService

_RANK_LADDER: list[tuple[str, int]] = [
    ("Rookie", 1),
    ("Rookie", 2),
    ("Rookie", 3),
    ("Bronze", 1),
    ("Bronze", 2),
    ("Bronze", 3),
    ("Silver", 1),
    ("Silver", 2),
    ("Silver", 3),
    ("Gold", 1),
    ("Gold", 2),
    ("Gold", 3),
    ("Platinum", 1),
    ("Platinum", 2),
    ("Platinum", 3),
    ("Legend", 1),
    ("Legend", 2),
    ("Legend", 3),
    ("King of Games", 0),
]

_GATE_KEY_COST_BY_LEVEL: dict[int, int] = {10: 5, 20: 10, 30: 15, 40: 25}
_VALID_GATE_BOSSES: dict[str, str] = {
    "yami_yugi": "Yami Yugi",
    "seto_kaiba": "Seto Kaiba",
    "joey_wheeler": "Joey Wheeler",
    "mai_valentine": "Mai Valentine",
}


def _starting_lp_for_format(duel_format: YgoDuelFormat) -> int:
    return 4000 if duel_format == "speed_duel" else 8000


def _wins_needed_to_promote(tier: str, division: int) -> int:
    if tier in ("Rookie", "Bronze"):
        return 2
    if tier in ("Silver", "Gold"):
        return 3
    if tier == "Platinum":
        return 4
    if tier == "Legend" and division < 3:
        return 4
    # Legend 3 -> King of Games exige 5 victorias seguidas
    return 5


class YgoMatchmakingAndGateService:
    """Gestiona colas PvP Casual/Ranked, escalera hasta King of Games y duelos en El Portal."""

    def __init__(
        self,
        ygo_service: YgoProgressionService,
        assessment_engine: YgoAssessmentAndTrophyEngine,
    ) -> None:
        self._ygo = ygo_service
        self._assessment = assessment_engine
        self._waiting_queue: list[dict] = []
        self._rooms: dict[str, YgoDuelRoom] = {}

    def _ensure_ranked_dict(self, user_id: str) -> dict:
        raw = self._ygo._ensure_profile(user_id)
        if "ranked" not in raw:
            raw["ranked"] = YgoRankedProfile().model_dump(mode="json")
            self._ygo._save_state()
        return raw["ranked"]

    def get_ranked_profile(self, user_id: str) -> YgoRankedProfile:
        return YgoRankedProfile.model_validate(self._ensure_ranked_dict(user_id))

    def list_gate_bosses(self, user_id: str) -> list[dict]:
        lv30_ok = self._ygo.is_feature_unlocked(user_id, "gate_lv30")
        lv40_ok = self._ygo.is_feature_unlocked(user_id, "gate_lv40_bosses")
        available_levels: list[int] = [10, 20]
        if lv30_ok:
            available_levels.append(30)
        if lv40_ok:
            available_levels.append(40)

        return [
            {
                "legendary_duelist_id": bid,
                "name": bname,
                "available_levels": available_levels,
                "base_key_costs": _GATE_KEY_COST_BY_LEVEL,
            }
            for bid, bname in _VALID_GATE_BOSSES.items()
        ]

    def enqueue_pvp(self, user_id: str, payload: MatchmakingEnqueueRequest) -> MatchmakingQueueResponse:
        if payload.mode == "ranked" and not self._ygo.is_feature_unlocked(user_id, "ranked_pvp"):
            raise PermissionError(
                "Los Duelos Clasificatorios (Ranked PvP) se desbloquean en la Fase 4 de Duel World (DM)."
            )

        # Limpiar ticket previo si el mismo usuario ya estaba en cola
        self._waiting_queue = [e for e in self._waiting_queue if e["user_id"] != user_id]

        # Buscar oponente esperando en el mismo modo y formato
        opponent_entry = next(
            (
                e
                for e in self._waiting_queue
                if e["mode"] == payload.mode and e["duel_format"] == payload.duel_format
            ),
            None,
        )
        if opponent_entry is not None:
            self._waiting_queue.remove(opponent_entry)
            room = YgoDuelRoom(
                room_id=str(uuid4()),
                mode=payload.mode,
                duel_format=payload.duel_format,
                starting_lp=_starting_lp_for_format(payload.duel_format),
                player1_id=opponent_entry["user_id"],
                player2_id=user_id,
                is_ai_duel=False,
            )
            self._rooms[room.room_id] = room
            return MatchmakingQueueResponse(status="matched", room=room)

        ticket_id = str(uuid4())
        self._waiting_queue.append(
            {
                "ticket_id": ticket_id,
                "user_id": user_id,
                "mode": payload.mode,
                "duel_format": payload.duel_format,
                "deck_id": payload.deck_id,
            }
        )
        return MatchmakingQueueResponse(status="searching", queue_ticket_id=ticket_id)

    def cancel_queue(self, user_id: str) -> bool:
        before = len(self._waiting_queue)
        self._waiting_queue = [e for e in self._waiting_queue if e["user_id"] != user_id]
        return len(self._waiting_queue) < before

    def start_gate_challenge(self, user_id: str, payload: GateChallengeRequest) -> YgoDuelRoom:
        if payload.legendary_duelist_id not in _VALID_GATE_BOSSES:
            raise LookupError("El Duelista Legendario del Portal no existe.")

        if payload.gate_level == 30 and not self._ygo.is_feature_unlocked(user_id, "gate_lv30"):
            raise PermissionError("El Portal Nv. 30 requiere alcanzar la Fase 3 en Duel World.")
        if payload.gate_level == 40 and not self._ygo.is_feature_unlocked(user_id, "gate_lv40_bosses"):
            raise PermissionError("Los Jefes de Portal Nv. 40 requieren alcanzar la Fase 10 en Duel World.")

        raw = self._ygo._ensure_profile(user_id)
        key_cost = _GATE_KEY_COST_BY_LEVEL[payload.gate_level] * payload.reward_multiplier
        if int(raw["wallet"]["gate_keys"]) < key_cost:
            raise ValueError(
                f"Necesitas {key_cost} Llaves de Portal para este duelo (tienes {raw['wallet']['gate_keys']})."
            )

        raw["wallet"]["gate_keys"] -= key_cost
        self._ygo._save_state()

        room = YgoDuelRoom(
            room_id=str(uuid4()),
            mode="ai_gate",
            duel_format=payload.duel_format,
            starting_lp=_starting_lp_for_format(payload.duel_format),
            player1_id=user_id,
            player2_id=f"ai:{payload.legendary_duelist_id}:lv{payload.gate_level}",
            is_ai_duel=True,
            gate_level=payload.gate_level,
            reward_multiplier=payload.reward_multiplier,
        )
        self._rooms[room.room_id] = room
        return room

    def get_room(self, room_id: str) -> YgoDuelRoom:
        room = self._rooms.get(room_id)
        if not room:
            raise LookupError("Sala de duelo no encontrada.")
        return room

    def _apply_ranked_result(self, user_id: str, outcome: str) -> dict:
        raw = self._ygo._ensure_profile(user_id)
        rk = self._ensure_ranked_dict(user_id)
        prev_label = rk["rank_label"]
        idx = _RANK_LADDER.index((rk["tier"], rk["division"]))

        promoted = False
        demoted = False
        kog_bonus_gems = 0

        if outcome == "win":
            rk["season_wins"] += 1
            rk["ranked_win_streak"] += 1
            rk["net_wins_in_division"] += 1
            streak_bonus = 5 if rk["ranked_win_streak"] >= 3 else 0
            rk["mmr"] += 25 + streak_bonus

            if rk["tier"] != "King of Games":
                needed = _wins_needed_to_promote(rk["tier"], rk["division"])
                is_legend_3 = rk["tier"] == "Legend" and rk["division"] == 3
                qualifies = (
                    rk["ranked_win_streak"] >= 5
                    if is_legend_3
                    else rk["net_wins_in_division"] >= needed
                )
                if qualifies and idx + 1 < len(_RANK_LADDER):
                    new_tier, new_div = _RANK_LADDER[idx + 1]
                    rk["tier"] = new_tier
                    rk["division"] = new_div
                    rk["rank_label"] = (
                        "King of Games" if new_tier == "King of Games" else f"{new_tier} {new_div}"
                    )
                    rk["net_wins_in_division"] = 0
                    promoted = True

                    if new_tier == "King of Games" and not rk["reached_kog"]:
                        rk["reached_kog"] = True
                        kog_bonus_gems = 200
                        raw["wallet"]["gems"] += kog_bonus_gems
                        raw.setdefault("unlocked_titles", ["Duelist"])
                        if "King of Games" not in raw["unlocked_titles"]:
                            raw["unlocked_titles"].append("King of Games")
                    else:
                        raw["wallet"]["gems"] += 30
        elif outcome == "loss":
            rk["season_losses"] += 1
            rk["ranked_win_streak"] = 0
            rk["mmr"] = max(800, int(rk["mmr"]) - 20)

            if rk["tier"] != "King of Games":
                rk["net_wins_in_division"] -= 1
                # Protección de descenso en Rookie, Bronze, Silver, Gold 1, Platinum 1 y Legend 1
                can_demote = rk["tier"] in ("Platinum", "Legend") and rk["division"] > 1
                if can_demote and rk["net_wins_in_division"] <= -3 and idx > 0:
                    new_tier, new_div = _RANK_LADDER[idx - 1]
                    rk["tier"] = new_tier
                    rk["division"] = new_div
                    rk["rank_label"] = f"{new_tier} {new_div}"
                    rk["net_wins_in_division"] = 0
                    demoted = True
                else:
                    rk["net_wins_in_division"] = max(-2, rk["net_wins_in_division"])

        self._ygo._save_state()
        return {
            "previous_rank": prev_label,
            "current_rank": rk["rank_label"],
            "promoted": promoted,
            "demoted": demoted,
            "kog_bonus_gems": kog_bonus_gems,
            "profile": YgoRankedProfile.model_validate(rk).model_dump(mode="json"),
        }

    def complete_room_duel(
        self, room_id: str, actor_user_id: str, payload: CompleteRoomDuelRequest
    ) -> dict:
        room = self.get_room(room_id)
        if room.status == "completed":
            raise ValueError("Este duelo ya fue liquidado.")
        if actor_user_id not in (room.player1_id, room.player2_id):
            raise PermissionError("No perteneces a esta sala de duelo.")

        room.status = "completed"
        room.winner_id = payload.winner_user_id

        human_players = [room.player1_id]
        if not room.is_ai_duel:
            human_players.append(room.player2_id)

        results_by_player: dict[str, dict] = {}
        for pid in human_players:
            if payload.winner_user_id is None:
                p_outcome = "draw"
            elif payload.winner_user_id == pid:
                p_outcome = "win"
            else:
                p_outcome = "loss"

            # Evaluar puntuación, cofres, misiones y trofeos (sin descontar llaves otra vez porque el Portal ya las cobró al abrir la sala)
            assess_req = DuelAssessmentRequest(
                outcome=p_outcome,  # type: ignore[arg-type]
                turns_taken=payload.turns_taken,
                lp_remaining=payload.lp_remaining if p_outcome == "win" else 0,
                starting_lp=room.starting_lp,
                comeback_victory=payload.comeback_victory if p_outcome == "win" else False,
                max_single_damage=payload.max_single_damage if p_outcome == "win" else 1000,
                cards_played=payload.cards_played,
                spells_activated=payload.spells_activated,
                traps_activated=payload.traps_activated,
                special_summons=payload.special_summons,
                is_gate_duel=False,
            )
            assessment = self._assessment.evaluate_duel(pid, assess_req)

            # Multiplicador de recompensas del Portal (x2 / x3) y bonus por Jefe Nv. 40
            extra_gate_bonus: dict = {}
            if room.is_ai_duel:
                raw_p = self._ygo._ensure_profile(pid)
                if room.reward_multiplier > 1:
                    bonus_gold = 300 * (room.reward_multiplier - 1)
                    raw_p["wallet"]["gold"] += bonus_gold
                    extra_gate_bonus["multiplier_bonus_gold"] = bonus_gold
                if room.gate_level == 40 and p_outcome == "win":
                    raw_p["wallet"]["tickets"]["SR"] += 1
                    extra_gate_bonus["boss_lv40_ticket"] = "SR"
                self._ygo._save_state()

            ranked_update = (
                self._apply_ranked_result(pid, p_outcome) if room.mode == "ranked" else None
            )
            results_by_player[pid] = {
                "outcome": p_outcome,
                "assessment": assessment.model_dump(mode="json"),
                "ranked_update": ranked_update,
                "gate_bonus": extra_gate_bonus,
            }

        return {
            "room": room.model_dump(mode="json"),
            "results": results_by_player,
        }