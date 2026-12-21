# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
﻿from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from card_tcg_ia.progression.legality_guard import validate_deck_legality
from card_tcg_ia.progression.pokemon.pokemon_models import (
    PokemonBattlePassStatus,
    PokemonFeatureKey,
    PokemonFeatureUnlockStatus,
    PokemonPartnerStatus,
    PokemonQuestProgress,
    PokemonTrainerOverview,
    PokemonWallet,
)

MAX_TRAINER_LEVEL = 100
MAX_BATTLE_PASS_TIER = 50
BATTLE_PASS_XP_PER_TIER = 200
PREMIUM_PASS_CRYSTAL_COST = 600

_PARTNER_CATALOG: list[dict] = [
    {"partner_id": "pikachu", "name": "Pikachu", "element_type": "Lightning", "unlock_level": 1},
    {"partner_id": "eevee", "name": "Eevee", "element_type": "Colorless", "unlock_level": 1},
    {"partner_id": "charizard", "name": "Charizard ex", "element_type": "Fire", "unlock_level": 3},
    {"partner_id": "gardevoir", "name": "Gardevoir ex", "element_type": "Psychic", "unlock_level": 5},
    {"partner_id": "mewtwo", "name": "Mewtwo ex", "element_type": "Psychic", "unlock_level": 6},
]

_POKEMON_FEATURE_RULES: list[tuple[PokemonFeatureKey, str, int]] = [
    ("casual_matches", "Partidas Casual Online (Standard / Pocket)", 1),
    ("solo_battles_beginner", "Desafíos Solo IA (Principiante / Intermedio)", 1),
    ("booster_shop", "Tienda de Sobres de Expansión", 1),
    ("card_crafting", "Intercambio y Fabricación con Trade Credits", 3),
    ("extra_deck_slots", "Ranuras Extra de Mazos Pokémon", 3),
    ("ranked_ladder", "Liga Clasificatoria Ranked (hasta Arceus League)", 4),
    ("wonder_pick", "Elección Mágica (Wonder Pick)", 6),
    ("solo_battles_master", "Desafíos Maestros IA (Recompensas EX)", 10),
    ("league_tournaments", "Torneos de Liga Pokémon", 10),
]


def _trainer_xp_needed(level: int) -> int:
    return 100 + (level - 1) * 50


def _build_default_quests() -> list[PokemonQuestProgress]:
    return [
        PokemonQuestProgress(
            quest_id="pkm-q-matches-2",
            description="Juega 2 partidas en Pokémon TCG",
            metric="matches_played",
            target=2,
            reward_crystals=60,
            reward_bp_xp=150,
        ),
        PokemonQuestProgress(
            quest_id="pkm-q-prizes-6",
            description="Toma 6 cartas de Premio en total",
            metric="prizes_taken",
            target=6,
            reward_crystals=80,
            reward_bp_xp=200,
        ),
        PokemonQuestProgress(
            quest_id="pkm-q-win-1",
            description="Gana 1 partida en cualquier modo",
            metric="matches_won",
            target=1,
            reward_crystals=100,
            reward_bp_xp=200,
        ),
    ]


class PokemonProgressionService:
    """Gestiona Nivel de Entrenador, Pase de Batalla, Misiones, Economía y Desbloqueos de Pokémon TCG."""

    def __init__(self, state_file_path: str | Path | None = None) -> None:
        self._state_path = Path(state_file_path) if state_file_path else None
        self._profiles: dict[str, dict] = {}
        if self._state_path and self._state_path.exists():
            self._load_state()

    def validate_deck_legality_for_save(
        self,
        *,
        deck_format: str,
        card_ids: Iterable[str],
        legality_lookup: Any | None = None,
    ) -> None:
        """Valida legalidad de cartas (banned/rotated/copias) antes de persistir un mazo Pokémon."""
        if legality_lookup is None:
            return
        validate_deck_legality(
            tcg_id="pokemon",
            format_id=deck_format,
            card_ids=card_ids,
            legality_lookup=legality_lookup,
        )

    def _save_state(self) -> None:
        if not self._state_path:
            return
        self._state_path.parent.mkdir(parents=True, exist_ok=True)
        self._state_path.write_text(
            json.dumps(self._profiles, ensure_ascii=False), encoding="utf-8"
        )

    def _load_state(self) -> None:
        if not self._state_path or not self._state_path.exists():
            return
        self._profiles = json.loads(self._state_path.read_text(encoding="utf-8"))

    def _ensure_profile(self, user_id: str) -> dict:
        if user_id not in self._profiles:
            self._profiles[user_id] = {
                "trainer_level": 1,
                "trainer_xp": 0,
                "xp_to_next_level": _trainer_xp_needed(1),
                "active_partner_id": "pikachu",
                "current_win_streak": 0,
                "wallet": PokemonWallet().model_dump(mode="json"),
                "battle_pass": PokemonBattlePassStatus().model_dump(mode="json"),
                "quests": [q.model_dump(mode="json") for q in _build_default_quests()],
            }
            self._save_state()
        return self._profiles[user_id]

    def _compute_features(self, trainer_level: int) -> list[PokemonFeatureUnlockStatus]:
        return [
            PokemonFeatureUnlockStatus(
                feature=key,
                title=title,
                required_level=req_lvl,
                unlocked=trainer_level >= req_lvl,
            )
            for key, title, req_lvl in _POKEMON_FEATURE_RULES
        ]

    def _compute_partners(self, trainer_level: int) -> list[PokemonPartnerStatus]:
        return [
            PokemonPartnerStatus(
                partner_id=spec["partner_id"],
                name=spec["name"],
                element_type=spec["element_type"],
                unlock_level=spec["unlock_level"],
                unlocked=trainer_level >= spec["unlock_level"],
            )
            for spec in _PARTNER_CATALOG
        ]

    def is_feature_unlocked(self, user_id: str, feature: PokemonFeatureKey) -> bool:
        raw = self._ensure_profile(user_id)
        lvl = int(raw["trainer_level"])
        for key, _title, req_lvl in _POKEMON_FEATURE_RULES:
            if key == feature:
                return lvl >= req_lvl
        return False

    def get_trainer_overview(self, user_id: str) -> PokemonTrainerOverview:
        raw = self._ensure_profile(user_id)
        lvl = int(raw["trainer_level"])
        return PokemonTrainerOverview(
            trainer_level=lvl,
            max_trainer_level=MAX_TRAINER_LEVEL,
            trainer_xp=int(raw["trainer_xp"]),
            xp_to_next_level=int(raw["xp_to_next_level"]),
            active_partner_id=raw["active_partner_id"],
            current_win_streak=int(raw.get("current_win_streak", 0)),
            wallet=PokemonWallet.model_validate(raw["wallet"]),
            battle_pass=PokemonBattlePassStatus.model_validate(raw["battle_pass"]),
            quests=[PokemonQuestProgress.model_validate(q) for q in raw["quests"]],
            partners=self._compute_partners(lvl),
            features=self._compute_features(lvl),
        )

    def select_partner(self, user_id: str, partner_id: str) -> PokemonTrainerOverview:
        raw = self._ensure_profile(user_id)
        lvl = int(raw["trainer_level"])
        spec = next((p for p in _PARTNER_CATALOG if p["partner_id"] == partner_id), None)
        if not spec:
            raise LookupError("El compañero Pokémon indicado no existe.")
        if lvl < int(spec["unlock_level"]):
            raise PermissionError(
                f"{spec['name']} se desbloquea al alcanzar el Nivel de Entrenador {spec['unlock_level']}."
            )
        raw["active_partner_id"] = partner_id
        self._save_state()
        return self.get_trainer_overview(user_id)

    def upgrade_premium_battle_pass(self, user_id: str) -> PokemonTrainerOverview:
        raw = self._ensure_profile(user_id)
        if raw["battle_pass"]["is_premium"]:
            raise ValueError("Ya tienes activo el Pase de Batalla Premium esta temporada.")
        if int(raw["wallet"]["crystals"]) < PREMIUM_PASS_CRYSTAL_COST:
            raise ValueError(
                f"Necesitas {PREMIUM_PASS_CRYSTAL_COST} Cristales para activar el Pase Premium."
            )
        raw["wallet"]["crystals"] -= PREMIUM_PASS_CRYSTAL_COST
        raw["battle_pass"]["is_premium"] = True
        raw["wallet"]["pack_hourglasses"] += 12
        self._save_state()
        return self.get_trainer_overview(user_id)

    def _add_battle_pass_xp(self, raw: dict, bp_xp: int) -> int:
        bp = raw["battle_pass"]
        tiers_gained = 0
        if int(bp["tier"]) >= MAX_BATTLE_PASS_TIER:
            return 0
        bp["xp"] = int(bp["xp"]) + bp_xp
        while int(bp["tier"]) < MAX_BATTLE_PASS_TIER and int(bp["xp"]) >= BATTLE_PASS_XP_PER_TIER:
            bp["xp"] -= BATTLE_PASS_XP_PER_TIER
            bp["tier"] = int(bp["tier"]) + 1
            tiers_gained += 1
            tier = int(bp["tier"])
            raw["wallet"]["crystals"] += 50 if tier % 5 == 0 else 25
            raw["wallet"]["trade_credits"] += 200 if bp["is_premium"] else 100
            if tier % 2 == 0:
                raw["wallet"]["pack_hourglasses"] += 4
        return tiers_gained

    def claim_quest_reward(self, user_id: str, quest_id: str) -> dict:
        raw = self._ensure_profile(user_id)
        for q in raw["quests"]:
            if q["quest_id"] == quest_id:
                if not q["completed"]:
                    raise ValueError("La misión aún no ha sido completada.")
                if q["claimed"]:
                    raise ValueError("La recompensa de esta misión ya fue reclamada.")
                q["claimed"] = True
                raw["wallet"]["crystals"] += int(q["reward_crystals"])
                bp_tiers = self._add_battle_pass_xp(raw, int(q["reward_bp_xp"]))
                self._save_state()
                return {
                    "quest_id": quest_id,
                    "crystals_awarded": int(q["reward_crystals"]),
                    "bp_xp_awarded": int(q["reward_bp_xp"]),
                    "bp_tiers_gained": bp_tiers,
                    "wallet": raw["wallet"],
                }
        raise LookupError("Misión diaria de Pokémon no encontrada.")

    def record_match_progress(
        self,
        user_id: str,
        *,
        outcome: str,
        prizes_taken: int = 0,
        evolutions_played: int = 0,
        kos_scored: int = 0,
    ) -> dict:
        raw = self._ensure_profile(user_id)
        prev_level = int(raw["trainer_level"])

        if outcome == "win":
            raw["current_win_streak"] = int(raw.get("current_win_streak", 0)) + 1
            trainer_xp_gained = 300 + prizes_taken * 20
            bp_xp_gained = 200 + prizes_taken * 15
            credits_gained = 150
        elif outcome == "draw":
            raw["current_win_streak"] = 0
            trainer_xp_gained = 150 + prizes_taken * 15
            bp_xp_gained = 120 + prizes_taken * 10
            credits_gained = 80
        else:
            raw["current_win_streak"] = 0
            trainer_xp_gained = 100 + prizes_taken * 15
            bp_xp_gained = 80 + prizes_taken * 10
            credits_gained = 50

        raw["wallet"]["trade_credits"] += credits_gained

        newly_completed_quests: list[str] = []
        for q in raw["quests"]:
            if q["completed"]:
                continue
            m = q["metric"]
            if m == "matches_played":
                q["current"] = min(q["target"], int(q["current"]) + 1)
            elif m == "matches_won" and outcome == "win":
                q["current"] = min(q["target"], int(q["current"]) + 1)
            elif m == "prizes_taken":
                q["current"] = min(q["target"], int(q["current"]) + int(prizes_taken))
            elif m == "evolutions_played":
                q["current"] = min(q["target"], int(q["current"]) + int(evolutions_played))
            if int(q["current"]) >= int(q["target"]):
                q["completed"] = True
                newly_completed_quests.append(q["quest_id"])

        levels_gained = 0
        level_up_crystals = 0
        if int(raw["trainer_level"]) < MAX_TRAINER_LEVEL:
            raw["trainer_xp"] = int(raw["trainer_xp"]) + trainer_xp_gained
            while (
                int(raw["trainer_level"]) < MAX_TRAINER_LEVEL
                and int(raw["trainer_xp"]) >= int(raw["xp_to_next_level"])
            ):
                raw["trainer_xp"] -= int(raw["xp_to_next_level"])
                raw["trainer_level"] = int(raw["trainer_level"]) + 1
                levels_gained += 1
                new_lvl = int(raw["trainer_level"])
                raw["xp_to_next_level"] = _trainer_xp_needed(new_lvl)
                bonus_crystals = 100 if new_lvl % 5 == 0 else 40
                level_up_crystals += bonus_crystals
                raw["wallet"]["crystals"] += bonus_crystals
                raw["wallet"]["pack_hourglasses"] += 6

        new_level = int(raw["trainer_level"])
        newly_unlocked_features = [
            title
            for _key, title, req_lvl in _POKEMON_FEATURE_RULES
            if prev_level < req_lvl <= new_level
        ]
        newly_unlocked_partners = [
            p["name"]
            for p in _PARTNER_CATALOG
            if prev_level < int(p["unlock_level"]) <= new_level
        ]

        bp_tiers_gained = self._add_battle_pass_xp(raw, bp_xp_gained)
        self._save_state()

        return {
            "trainer_xp_gained": trainer_xp_gained,
            "levels_gained": levels_gained,
            "level_up_crystals": level_up_crystals,
            "bp_xp_gained": bp_xp_gained,
            "bp_tiers_gained": bp_tiers_gained,
            "kos_scored": kos_scored,
            "newly_completed_quests": newly_completed_quests,
            "newly_unlocked_features": newly_unlocked_features,
            "newly_unlocked_partners": newly_unlocked_partners,
            "overview": self.get_trainer_overview(user_id).model_dump(mode="json"),
        }