# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
﻿from __future__ import annotations

from uuid import uuid4

from card_tcg_ia.progression.pokemon.pokemon_assessment import PokemonAssessmentAndEmblemEngine
from card_tcg_ia.progression.pokemon.pokemon_models import (
    CompletePokemonRoomRequest,
    PokemonLeagueTier,
    PokemonMatchEvaluationRequest,
    PokemonMatchFormat,
    PokemonMatchmakingRequest,
    PokemonMatchRoom,
    PokemonQueueResponse,
    PokemonRankedProfile,
    PokemonSoloTrialRequest,
)
from card_tcg_ia.progression.pokemon.pokemon_service import PokemonProgressionService

# Umbrales de Puntos de Liga (League Points) estilo Pokémon TCG Live
_LEAGUE_THRESHOLDS: list[tuple[PokemonLeagueTier, int]] = [
    ("Quick League", 0),
    ("Poké League", 200),
    ("Great League", 500),
    ("Ultra League", 900),
    ("Master League", 1300),
    ("Arceus League", 1600),
]

_SOLO_TRIAL_BOSSES: dict[str, dict] = {
    "brock_onix": {"name": "Gym Leader Brock", "featured_deck": "Fighting / Rock Defense"},
    "misty_starmie": {"name": "Gym Leader Misty", "featured_deck": "Water Rapid Starmie ex"},
    "surge_raichu": {"name": "Lt. Surge", "featured_deck": "Lightning High Voltage"},
    "cynthia_garchomp": {"name": "Champion Cynthia", "featured_deck": "Dragon Garchomp ex"},
    "leon_charizard": {"name": "Champion Leon", "featured_deck": "Fire Tera Charizard ex"},
}


def _prize_target_for_format(match_format: PokemonMatchFormat) -> int:
    return 6 if match_format == "standard" else 3


def _league_for_points(points: int) -> PokemonLeagueTier:
    current: PokemonLeagueTier = "Quick League"
    for league_name, min_pts in _LEAGUE_THRESHOLDS:
        if points >= min_pts:
            current = league_name
    return current


def _floor_for_league(league: PokemonLeagueTier) -> int:
    for league_name, min_pts in _LEAGUE_THRESHOLDS:
        if league_name == league:
            return min_pts
    return 0


class PokemonMatchmakingAndTrialsService:
    """Gestiona colas PvP Casual/Ranked, escalera hasta Arceus League y Desafíos Solo IA."""

    def __init__(
        self,
        pkm_service: PokemonProgressionService,
        assessment_engine: PokemonAssessmentAndEmblemEngine,
    ) -> None:
        self._pkm = pkm_service
        self._assessment = assessment_engine
        self._waiting_queue: list[dict] = []
        self._rooms: dict[str, PokemonMatchRoom] = {}

    def _ensure_ranked_dict(self, user_id: str) -> dict:
        raw = self._pkm._ensure_profile(user_id)
        if "ranked" not in raw:
            raw["ranked"] = PokemonRankedProfile().model_dump(mode="json")
            self._pkm._save_state()
        return raw["ranked"]

    def get_ranked_profile(self, user_id: str) -> PokemonRankedProfile:
        return PokemonRankedProfile.model_validate(self._ensure_ranked_dict(user_id))

    def list_solo_trials(self, user_id: str) -> list[dict]:
        master_ok = self._pkm.is_feature_unlocked(user_id, "solo_battles_master")
        diffs = ["beginner", "intermediate"]
        if master_ok:
            diffs.extend(["expert", "master"])
        return [
            {
                "trainer_boss_id": bid,
                "name": spec["name"],
                "featured_deck": spec["featured_deck"],
                "available_difficulties": diffs,
            }
            for bid, spec in _SOLO_TRIAL_BOSSES.items()
        ]

    def enqueue_pvp(
        self, user_id: str, payload: PokemonMatchmakingRequest
    ) -> PokemonQueueResponse:
        if payload.mode == "ranked" and not self._pkm.is_feature_unlocked(
            user_id, "ranked_ladder"
        ):
            raise PermissionError(
                "La Liga Clasificatoria Ranked se desbloquea en el Nivel de Entrenador 4."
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
            room = PokemonMatchRoom(
                room_id=str(uuid4()),
                mode=payload.mode,
                match_format=payload.match_format,
                prize_target=_prize_target_for_format(payload.match_format),
                player1_id=opponent_entry["user_id"],
                player2_id=user_id,
                is_ai_match=False,
            )
            self._rooms[room.room_id] = room
            return PokemonQueueResponse(status="matched", room=room)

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
        return PokemonQueueResponse(status="searching", queue_ticket_id=ticket_id)

    def cancel_queue(self, user_id: str) -> bool:
        before = len(self._waiting_queue)
        self._waiting_queue = [e for e in self._waiting_queue if e["user_id"] != user_id]
        return len(self._waiting_queue) < before

    def start_solo_trial(
        self, user_id: str, payload: PokemonSoloTrialRequest
    ) -> PokemonMatchRoom:
        if payload.trainer_boss_id not in _SOLO_TRIAL_BOSSES:
            raise LookupError("El Entrenador Jefe indicado no existe en Solo Trials.")
        if payload.difficulty in ("expert", "master") and not self._pkm.is_feature_unlocked(
            user_id, "solo_battles_master"
        ):
            raise PermissionError(
                "Los Desafíos Expert y Master requieren alcanzar el Nivel de Entrenador 10."
            )

        room = PokemonMatchRoom(
            room_id=str(uuid4()),
            mode="solo_trial",
            match_format=payload.match_format,
            prize_target=_prize_target_for_format(payload.match_format),
            player1_id=user_id,
            player2_id=f"ai:{payload.trainer_boss_id}:{payload.difficulty}",
            is_ai_match=True,
            trial_difficulty=payload.difficulty,
        )
        self._rooms[room.room_id] = room
        return room

    def get_room(self, room_id: str) -> PokemonMatchRoom:
        room = self._rooms.get(room_id)
        if not room:
            raise LookupError("Sala de partida Pokémon no encontrada.")
        return room

    def _apply_ranked_result(self, user_id: str, outcome: str) -> dict:
        raw = self._pkm._ensure_profile(user_id)
        rk = self._ensure_ranked_dict(user_id)
        prev_league: PokemonLeagueTier = rk["league"]

        promoted = False
        arceus_bonus_crystals = 0

        if outcome == "win":
            rk["season_wins"] += 1
            rk["ranked_win_streak"] += 1
            streak_bonus = 10 if rk["ranked_win_streak"] >= 3 else 0
            pts_gain = 40 + streak_bonus
            rk["league_points"] = int(rk["league_points"]) + pts_gain
            rk["mmr"] = int(rk["mmr"]) + 25 + (5 if streak_bonus else 0)

            new_league = _league_for_points(int(rk["league_points"]))
            if new_league != prev_league:
                rk["league"] = new_league
                promoted = True
                if new_league == "Arceus League" and not rk["reached_arceus"]:
                    rk["reached_arceus"] = True
                    arceus_bonus_crystals = 250
                    raw["wallet"]["crystals"] += arceus_bonus_crystals
                    raw["wallet"]["trade_credits"] += 500
                    raw.setdefault("unlocked_titles", ["Rookie Trainer"])
                    if "Arceus League Master" not in raw["unlocked_titles"]:
                        raw["unlocked_titles"].append("Arceus League Master")
                else:
                    raw["wallet"]["crystals"] += 50
        elif outcome == "loss":
            rk["season_losses"] += 1
            rk["ranked_win_streak"] = 0
            rk["mmr"] = max(800, int(rk["mmr"]) - 20)
            # Quick y Poké League no restan puntos; ligas superiores respetan piso de liga
            if prev_league not in ("Quick League", "Poké League"):
                floor_pts = _floor_for_league(prev_league)
                rk["league_points"] = max(floor_pts, int(rk["league_points"]) - 15)

        self._pkm._save_state()
        return {
            "previous_league": prev_league,
            "current_league": rk["league"],
            "league_points": rk["league_points"],
            "promoted": promoted,
            "arceus_bonus_crystals": arceus_bonus_crystals,
            "profile": PokemonRankedProfile.model_validate(rk).model_dump(mode="json"),
        }

    def complete_room_match(
        self, room_id: str, actor_user_id: str, payload: CompletePokemonRoomRequest
    ) -> dict:
        room = self.get_room(room_id)
        if room.status == "completed":
            raise ValueError("Esta partida Pokémon ya fue liquidada.")
        if actor_user_id not in (room.player1_id, room.player2_id):
            raise PermissionError("No perteneces a esta sala de partida.")

        room.status = "completed"
        room.winner_id = payload.winner_user_id

        human_players = [room.player1_id]
        if not room.is_ai_match:
            human_players.append(room.player2_id)

        results_by_player: dict[str, dict] = {}
        for pid in human_players:
            if payload.winner_user_id is None:
                p_outcome = "draw"
                my_prizes = min(room.prize_target, payload.loser_prizes_taken)
                opp_prizes = my_prizes
            elif payload.winner_user_id == pid:
                p_outcome = "win"
                my_prizes = min(room.prize_target, payload.winner_prizes_taken)
                opp_prizes = min(room.prize_target, payload.loser_prizes_taken)
            else:
                p_outcome = "loss"
                my_prizes = min(room.prize_target, payload.loser_prizes_taken)
                opp_prizes = min(room.prize_target, payload.winner_prizes_taken)

            eval_req = PokemonMatchEvaluationRequest(
                outcome=p_outcome,  # type: ignore[arg-type]
                match_format=room.match_format,
                turns_taken=payload.turns_taken,
                prizes_taken=my_prizes,
                opponent_prizes_taken=opp_prizes,
                kos_scored=max(1, my_prizes // 2) if my_prizes > 0 else 0,
                ex_pokemon_koed=payload.ex_pokemon_koed if p_outcome == "win" else 0,
                evolutions_played=payload.evolutions_played,
                supporters_played=payload.supporters_played,
                max_single_attack_damage=(
                    payload.max_single_attack_damage if p_outcome == "win" else 90
                ),
                weakness_exploited=payload.weakness_exploited if p_outcome == "win" else False,
            )
            evaluation = self._assessment.evaluate_match(pid, eval_req)

            trial_bonus: dict = {}
            if room.is_ai_match and p_outcome == "win":
                raw_p = self._pkm._ensure_profile(pid)
                if room.trial_difficulty == "master":
                    raw_p["wallet"]["pack_hourglasses"] += 12
                    raw_p["wallet"]["trade_credits"] += 250
                    trial_bonus = {"pack_hourglasses": 12, "trade_credits": 250}
                elif room.trial_difficulty == "expert":
                    raw_p["wallet"]["pack_hourglasses"] += 6
                    raw_p["wallet"]["trade_credits"] += 120
                    trial_bonus = {"pack_hourglasses": 6, "trade_credits": 120}
                else:
                    raw_p["wallet"]["pack_hourglasses"] += 2
                    trial_bonus = {"pack_hourglasses": 2}
                self._pkm._save_state()

            ranked_update = (
                self._apply_ranked_result(pid, p_outcome) if room.mode == "ranked" else None
            )
            results_by_player[pid] = {
                "outcome": p_outcome,
                "evaluation": evaluation.model_dump(mode="json"),
                "ranked_update": ranked_update,
                "trial_bonus": trial_bonus,
            }

        return {
            "room": room.model_dump(mode="json"),
            "results": results_by_player,
        }