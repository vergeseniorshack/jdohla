# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
﻿from __future__ import annotations

from uuid import uuid4

from card_tcg_ia.progression.magic.magic_assessment import MagicAssessmentAndAchievementEngine
from card_tcg_ia.progression.magic.magic_models import (
    CompleteMagicRoomRequest,
    MagicBotChallengeRequest,
    MagicMatchEvaluationRequest,
    MagicMatchFormat,
    MagicMatchmakingRequest,
    MagicMatchRoom,
    MagicQueueResponse,
    MagicRankedProfile,
    MagicRankTier,
)
from card_tcg_ia.progression.magic.magic_service import MagicProgressionService

_ORDERED_TIERS: list[MagicRankTier] = [
    "Bronze",
    "Silver",
    "Gold",
    "Platinum",
    "Diamond",
    "Mythic",
]
_PIPS_PER_DIVISION = 6

_BOT_CHALLENGES: dict[str, dict] = {
    "sparky_wisp": {"name": "Sparky (Arena Practice Bot)", "colors": ["W", "U"]},
    "white_vigilance": {"name": "Color Challenge: Elspeth's Phalanx", "colors": ["W"]},
    "blue_arcana": {"name": "Color Challenge: Jace's Illusions", "colors": ["U"]},
    "black_undying": {"name": "Color Challenge: Liliana's Legion", "colors": ["B"]},
    "red_inferno": {"name": "Color Challenge: Chandra's Pyromancy", "colors": ["R"]},
    "bolas_archenemy": {"name": "Archenemy Boss: Nicol Bolas", "colors": ["U", "B", "R"]},
}


def _starting_life_for_format(match_format: MagicMatchFormat) -> int:
    return 25 if match_format == "brawl_commander" else 20


def _best_of_for_format(match_format: MagicMatchFormat) -> int:
    return 3 if match_format == "standard_bo3" else 1


def _format_mythic_label(mmr: int) -> tuple[str, int | None, int | None]:
    if mmr >= 1750:
        rank_num = max(1, 1500 - (mmr - 1750) * 5)
        return f"Mythic #{rank_num}", None, rank_num
    pct = min(99, max(85, 85 + (mmr - 1500) // 20))
    return f"Mythic {pct}%", pct, None


class MagicMatchmakingAndSparkyService:
    """Gestiona colas Play/Ranked (Bo1, Bo3 y Brawl), escalera de Pips hasta Mythic y desafíos Sparky IA."""

    def __init__(
        self,
        mtg_service: MagicProgressionService,
        assessment_engine: MagicAssessmentAndAchievementEngine,
    ) -> None:
        self._mtg = mtg_service
        self._assessment = assessment_engine
        self._waiting_queue: list[dict] = []
        self._rooms: dict[str, MagicMatchRoom] = {}

    def _ensure_ranked_dict(self, user_id: str) -> dict:
        raw = self._mtg._ensure_profile(user_id)
        if "ranked" not in raw:
            raw["ranked"] = MagicRankedProfile().model_dump(mode="json")
            self._mtg._save_state()
        return raw["ranked"]

    def get_ranked_profile(self, user_id: str) -> MagicRankedProfile:
        return MagicRankedProfile.model_validate(self._ensure_ranked_dict(user_id))

    def list_bot_challenges(self, user_id: str) -> list[dict]:
        boss_unlocked = int(self._mtg._ensure_profile(user_id)["spark_level"]) >= 10
        diffs = ["sparky_practice", "color_challenge"]
        if boss_unlocked:
            diffs.append("planeswalker_boss")
        return [
            {
                "challenge_id": cid,
                "name": spec["name"],
                "colors": spec["colors"],
                "available_difficulties": diffs,
            }
            for cid, spec in _BOT_CHALLENGES.items()
        ]

    def enqueue_pvp(
        self, user_id: str, payload: MagicMatchmakingRequest
    ) -> MagicQueueResponse:
        if payload.match_format == "brawl_commander" and not self._mtg.is_feature_unlocked(
            user_id, "brawl_commander_mode"
        ):
            raise PermissionError(
                "El formato Brawl / Commander se desbloquea en el Nivel de Chispa 6."
            )
        if payload.mode == "ranked":
            if payload.match_format == "brawl_commander":
                raise ValueError(
                    "En MTG Arena el formato Brawl se juega en cola Play, usa standard_bo1 o standard_bo3 para Ranked."
                )
            if not self._mtg.is_feature_unlocked(user_id, "ranked_constructed"):
                raise PermissionError(
                    "La Escalera Ranked Constructed se desbloquea en el Nivel de Chispa 4."
                )

        self._waiting_queue = [e for e in self._waiting_queue if e["user_id"] != user_id]

        opponent_entry = next(
            (
                e
                for e in self._waiting_queue
                if e["mode"] == payload.mode and e["match_format"] == payload.match_format
            ),
            None,
        )
        if opponent_entry is not None:
            self._waiting_queue.remove(opponent_entry)
            room = MagicMatchRoom(
                room_id=str(uuid4()),
                mode=payload.mode,
                match_format=payload.match_format,
                starting_life=_starting_life_for_format(payload.match_format),
                best_of=_best_of_for_format(payload.match_format),  # type: ignore[arg-type]
                player1_id=opponent_entry["user_id"],
                player2_id=user_id,
                is_ai_match=False,
            )
            self._rooms[room.room_id] = room
            return MagicQueueResponse(status="matched", room=room)

        ticket_id = str(uuid4())
        self._waiting_queue.append(
            {
                "ticket_id": ticket_id,
                "user_id": user_id,
                "mode": payload.mode,
                "match_format": payload.match_format,
                "deck_id": payload.deck_id,
            }
        )
        return MagicQueueResponse(status="searching", queue_ticket_id=ticket_id)

    def cancel_queue(self, user_id: str) -> bool:
        before = len(self._waiting_queue)
        self._waiting_queue = [e for e in self._waiting_queue if e["user_id"] != user_id]
        return len(self._waiting_queue) < before

    def start_bot_challenge(
        self, user_id: str, payload: MagicBotChallengeRequest
    ) -> MagicMatchRoom:
        if payload.challenge_id not in _BOT_CHALLENGES:
            raise LookupError("El desafío de Sparky / Color Challenge indicado no existe.")
        if payload.match_format == "brawl_commander" and not self._mtg.is_feature_unlocked(
            user_id, "brawl_commander_mode"
        ):
            raise PermissionError(
                "El formato Brawl / Commander se desbloquea en el Nivel de Chispa 6."
            )
        if (
            payload.difficulty == "planeswalker_boss"
            and int(self._mtg._ensure_profile(user_id)["spark_level"]) < 10
        ):
            raise PermissionError(
                "El desafío Archenemy Boss requiere alcanzar el Nivel de Chispa 10."
            )

        room = MagicMatchRoom(
            room_id=str(uuid4()),
            mode="bot_challenge",
            match_format=payload.match_format,
            starting_life=_starting_life_for_format(payload.match_format),
            best_of=_best_of_for_format(payload.match_format),  # type: ignore[arg-type]
            player1_id=user_id,
            player2_id=f"ai:{payload.challenge_id}:{payload.difficulty}",
            is_ai_match=True,
            bot_difficulty=payload.difficulty,
        )
        self._rooms[room.room_id] = room
        return room

    def get_room(self, room_id: str) -> MagicMatchRoom:
        room = self._rooms.get(room_id)
        if not room:
            raise LookupError("Sala de partida de Magic no encontrada.")
        return room

    def _apply_ranked_result(self, user_id: str, outcome: str, best_of: int) -> dict:
        raw = self._mtg._ensure_profile(user_id)
        rk = self._ensure_ranked_dict(user_id)
        prev_label = rk["rank_label"]
        bo_mult = 2 if best_of == 3 else 1

        promoted = False
        mythic_bonus_gems = 0

        if outcome == "win":
            rk["season_wins"] = int(rk["season_wins"]) + 1
            rk["mmr"] = int(rk["mmr"]) + 30 * bo_mult

            if rk["tier"] == "Mythic":
                lbl, pct, num = _format_mythic_label(int(rk["mmr"]))
                rk["rank_label"] = lbl
                rk["mythic_percentile"] = pct
                rk["mythic_leaderboard_number"] = num
            else:
                base_pips = 2 if rk["tier"] in ("Bronze", "Silver", "Gold") else 1
                rk["pips"] = int(rk["pips"]) + base_pips * bo_mult

                while int(rk["pips"]) >= _PIPS_PER_DIVISION and rk["tier"] != "Mythic":
                    rk["pips"] = int(rk["pips"]) - _PIPS_PER_DIVISION
                    promoted = True
                    if int(rk["division"]) > 1:
                        rk["division"] = int(rk["division"]) - 1
                        rk["rank_label"] = f"{rk['tier']} {rk['division']}"
                    else:
                        t_idx = _ORDERED_TIERS.index(rk["tier"])
                        next_tier = _ORDERED_TIERS[t_idx + 1]
                        rk["tier"] = next_tier
                        if next_tier == "Mythic":
                            rk["division"] = 0
                            rk["pips"] = 0
                            rk["mmr"] = max(1650, int(rk["mmr"]))
                            lbl, pct, num = _format_mythic_label(int(rk["mmr"]))
                            rk["rank_label"] = lbl
                            rk["mythic_percentile"] = pct
                            rk["mythic_leaderboard_number"] = num
                            if not rk["reached_mythic"]:
                                rk["reached_mythic"] = True
                                mythic_bonus_gems = 300
                                raw["wallet"]["gems"] += mythic_bonus_gems
                                raw["wallet"]["gold"] += 1000
                                raw.setdefault("unlocked_titles", ["Novice Planeswalker"])
                                if "Mythic Invoker" not in raw["unlocked_titles"]:
                                    raw["unlocked_titles"].append("Mythic Invoker")
                        else:
                            rk["division"] = 4
                            rk["rank_label"] = f"{next_tier} 4"
                            raw["wallet"]["gold"] += 300
        elif outcome == "loss":
            rk["season_losses"] = int(rk["season_losses"]) + 1
            rk["mmr"] = max(900, int(rk["mmr"]) - 20 * bo_mult)

            if rk["tier"] == "Mythic":
                lbl, pct, num = _format_mythic_label(int(rk["mmr"]))
                rk["rank_label"] = lbl
                rk["mythic_percentile"] = pct
                rk["mythic_leaderboard_number"] = num
            elif rk["tier"] != "Bronze":
                loss_pips = bo_mult
                rk["pips"] = int(rk["pips"]) - loss_pips
                if int(rk["pips"]) < 0:
                    # Piso protegido de liga: en División 4 no cae a la liga inferior
                    if int(rk["division"]) < 4:
                        rk["division"] = int(rk["division"]) + 1
                        rk["pips"] = _PIPS_PER_DIVISION - 1
                        rk["rank_label"] = f"{rk['tier']} {rk['division']}"
                    else:
                        rk["pips"] = 0

        self._mtg._save_state()
        return {
            "previous_rank": prev_label,
            "current_rank": rk["rank_label"],
            "promoted": promoted,
            "mythic_bonus_gems": mythic_bonus_gems,
            "profile": MagicRankedProfile.model_validate(rk).model_dump(mode="json"),
        }

    def complete_room_match(
        self, room_id: str, actor_user_id: str, payload: CompleteMagicRoomRequest
    ) -> dict:
        room = self.get_room(room_id)
        if room.status == "completed":
            raise ValueError("Esta sala de Magic ya fue liquidada.")
        if actor_user_id not in (room.player1_id, room.player2_id):
            raise PermissionError("No perteneces a esta sala de Magic.")

        room.status = "completed"
        room.winner_id = payload.winner_user_id

        human_players = [room.player1_id]
        if not room.is_ai_match:
            human_players.append(room.player2_id)

        results_by_player: dict[str, dict] = {}
        for pid in human_players:
            if payload.winner_user_id is None:
                p_outcome = "draw"
            elif payload.winner_user_id == pid:
                p_outcome = "win"
            else:
                p_outcome = "loss"

            eval_req = MagicMatchEvaluationRequest(
                outcome=p_outcome,  # type: ignore[arg-type]
                turns_taken=payload.turns_taken,
                life_remaining=payload.winner_life_remaining if p_outcome == "win" else 0,
                spells_cast=payload.spells_cast,
                max_spells_single_turn=payload.max_spells_single_turn if p_outcome == "win" else 2,
                lands_played=payload.lands_played,
                creatures_attacked=payload.creatures_attacked,
                creature_spells_cast=payload.creature_spells_cast,
                planeswalker_ultimates_used=(
                    payload.planeswalker_ultimates_used if p_outcome == "win" else 0
                ),
                mill_victory=payload.mill_victory if p_outcome == "win" else False,
                poison_victory=payload.poison_victory if p_outcome == "win" else False,
                max_noncombat_damage_turn=(
                    payload.max_noncombat_damage_turn if p_outcome == "win" else 0
                ),
            )
            evaluation = self._assessment.evaluate_match(pid, eval_req)

            bot_bonus: dict = {}
            if room.is_ai_match and p_outcome == "win":
                raw_p = self._mtg._ensure_profile(pid)
                if room.bot_difficulty == "planeswalker_boss":
                    raw_p["wallet"]["wildcards"]["R"] += 1
                    raw_p["wallet"]["gold"] += 500
                    bot_bonus = {"rare_wildcard": 1, "gold": 500}
                elif room.bot_difficulty == "color_challenge":
                    raw_p["wallet"]["wildcards"]["U"] += 1
                    raw_p["wallet"]["gold"] += 200
                    bot_bonus = {"uncommon_wildcard": 1, "gold": 200}
                else:
                    raw_p["wallet"]["gold"] += 100
                    bot_bonus = {"gold": 100}
                self._mtg._save_state()

            ranked_update = (
                self._apply_ranked_result(pid, p_outcome, room.best_of)
                if room.mode == "ranked"
                else None
            )
            results_by_player[pid] = {
                "outcome": p_outcome,
                "evaluation": evaluation.model_dump(mode="json"),
                "ranked_update": ranked_update,
                "bot_bonus": bot_bonus,
            }

        return {
            "room": room.model_dump(mode="json"),
            "results": results_by_player,
        }