# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
﻿from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from card_tcg_ia.progression.legality_guard import validate_deck_legality
from card_tcg_ia.progression.magic.magic_models import (
    MagicDailyQuest,
    MagicFeatureKey,
    MagicFeatureUnlockStatus,
    MagicPlaneswalkerOverview,
    MagicSetMasteryStatus,
    MagicWallet,
    PlaneswalkerAvatarStatus,
)

MAX_SPARK_LEVEL = 100
MAX_MASTERY_TIER = 60
MASTERY_XP_PER_TIER = 1000
MASTERY_PASS_GEM_COST = 600

_PLANESWALKER_CATALOG: list[dict] = [
    {"avatar_id": "jace_beleren", "name": "Jace, the Mind Sculptor", "mana_colors": ["U"], "unlock_level": 1},
    {"avatar_id": "chandra_nalaar", "name": "Chandra, Torch of Defiance", "mana_colors": ["R"], "unlock_level": 1},
    {"avatar_id": "liliana_vess", "name": "Liliana of the Veil", "mana_colors": ["B"], "unlock_level": 3},
    {"avatar_id": "ajani_goldmane", "name": "Ajani, Mentor of Heroes", "mana_colors": ["W", "G"], "unlock_level": 5},
    {"avatar_id": "nicol_bolas", "name": "Nicol Bolas, Dragon-God", "mana_colors": ["U", "B", "R"], "unlock_level": 8},
]

_MAGIC_FEATURE_RULES: list[tuple[MagicFeatureKey, str, int]] = [
    ("casual_play", "Cola Play Casual (Standard Bo1)", 1),
    ("sparky_bot_match", "Práctica contra Sparky & Color Challenges", 1),
    ("pack_store", "Tienda de Sobres (con Progreso de Wildcard Wheel)", 1),
    ("wildcard_crafting", "Redención de Comodines (Wildcard Crafting 1:1)", 3),
    ("extra_deck_slots", "Ranuras Extra de Grimorios / Mazos", 3),
    ("ranked_constructed", "Escalera Ranked Constructed (Bronze -> Mythic)", 4),
    ("brawl_commander_mode", "Formato Brawl / Commander (100 cartas Singleton)", 6),
    ("premier_draft_events", "Eventos Limitados / Premier Draft", 10),
    ("midweek_magic_events", "Eventos Especiales Midweek Magic", 10),
]


def _spark_xp_needed(level: int) -> int:
    return 100 + (level - 1) * 50


def _build_initial_magic_quests() -> list[MagicDailyQuest]:
    return [
        MagicDailyQuest(
            quest_id="mtg-q-spells",
            description="Lanza 12 hechizos de cualquier color",
            metric="spells_cast",
            target=12,
            reward_gold=500,
            reward_mastery_xp=500,
        ),
        MagicDailyQuest(
            quest_id="mtg-q-lands",
            description="Juega 10 tierras en tus partidas",
            metric="lands_played",
            target=10,
            reward_gold=500,
            reward_mastery_xp=500,
        ),
        MagicDailyQuest(
            quest_id="mtg-q-wins",
            description="Gana 2 partidas en cualquier formato de Magic",
            metric="matches_won",
            target=2,
            reward_gold=750,
            reward_mastery_xp=500,
        ),
    ]


class MagicProgressionService:
    """Gestiona Nivel de Chispa (Spark), Set Mastery Pass, Misiones de Color, Wildcards y Desbloqueos."""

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
        """Valida legalidad de cartas (banned/rotated/copias) antes de persistir un mazo Magic."""
        if legality_lookup is None:
            return
        validate_deck_legality(
            tcg_id="magic",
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
                "spark_level": 1,
                "spark_xp": 0,
                "xp_to_next_level": _spark_xp_needed(1),
                "active_avatar_id": "jace_beleren",
                "current_win_streak": 0,
                "rerolls_available": 1,
                "wallet": MagicWallet().model_dump(mode="json"),
                "set_mastery": MagicSetMasteryStatus().model_dump(mode="json"),
                "quests": [q.model_dump(mode="json") for q in _build_initial_magic_quests()],
            }
            self._save_state()
        return self._profiles[user_id]

    def _compute_features(self, spark_level: int) -> list[MagicFeatureUnlockStatus]:
        return [
            MagicFeatureUnlockStatus(
                feature=key,
                title=title,
                required_level=req_lvl,
                unlocked=spark_level >= req_lvl,
            )
            for key, title, req_lvl in _MAGIC_FEATURE_RULES
        ]

    def _compute_avatars(self, spark_level: int) -> list[PlaneswalkerAvatarStatus]:
        return [
            PlaneswalkerAvatarStatus(
                avatar_id=spec["avatar_id"],
                name=spec["name"],
                mana_colors=spec["mana_colors"],
                unlock_level=spec["unlock_level"],
                unlocked=spark_level >= spec["unlock_level"],
            )
            for spec in _PLANESWALKER_CATALOG
        ]

    def is_feature_unlocked(self, user_id: str, feature: MagicFeatureKey) -> bool:
        raw = self._ensure_profile(user_id)
        lvl = int(raw["spark_level"])
        for key, _title, req_lvl in _MAGIC_FEATURE_RULES:
            if key == feature:
                return lvl >= req_lvl
        return False

    def get_overview(self, user_id: str) -> MagicPlaneswalkerOverview:
        raw = self._ensure_profile(user_id)
        lvl = int(raw["spark_level"])
        return MagicPlaneswalkerOverview(
            spark_level=lvl,
            max_spark_level=MAX_SPARK_LEVEL,
            spark_xp=int(raw["spark_xp"]),
            xp_to_next_level=int(raw["xp_to_next_level"]),
            active_avatar_id=raw["active_avatar_id"],
            current_win_streak=int(raw.get("current_win_streak", 0)),
            rerolls_available=int(raw.get("rerolls_available", 0)),
            wallet=MagicWallet.model_validate(raw["wallet"]),
            set_mastery=MagicSetMasteryStatus.model_validate(raw["set_mastery"]),
            quests=[MagicDailyQuest.model_validate(q) for q in raw["quests"]],
            avatars=self._compute_avatars(lvl),
            features=self._compute_features(lvl),
        )

    def select_planeswalker(self, user_id: str, avatar_id: str) -> MagicPlaneswalkerOverview:
        raw = self._ensure_profile(user_id)
        lvl = int(raw["spark_level"])
        spec = next((a for a in _PLANESWALKER_CATALOG if a["avatar_id"] == avatar_id), None)
        if not spec:
            raise LookupError("El avatar de Planeswalker indicado no existe.")
        if lvl < int(spec["unlock_level"]):
            raise PermissionError(
                f"{spec['name']} se desbloquea al alcanzar el Nivel de Chispa {spec['unlock_level']}."
            )
        raw["active_avatar_id"] = avatar_id
        self._save_state()
        return self.get_overview(user_id)

    def unlock_mastery_pass(self, user_id: str) -> MagicPlaneswalkerOverview:
        raw = self._ensure_profile(user_id)
        sm = raw["set_mastery"]
        if sm["is_mastery_pass_unlocked"]:
            raise ValueError("El Set Mastery Pass ya está activo en tu cuenta.")
        if int(raw["wallet"]["gems"]) < MASTERY_PASS_GEM_COST:
            raise ValueError(
                f"Necesitas {MASTERY_PASS_GEM_COST} Gemas para activar el Set Mastery Pass."
            )
        raw["wallet"]["gems"] -= MASTERY_PASS_GEM_COST
        sm["is_mastery_pass_unlocked"] = True
        sm["mastery_orbs"] = int(sm["mastery_orbs"]) + 2
        raw["wallet"]["draft_tokens"] = int(raw["wallet"]["draft_tokens"]) + 1
        self._save_state()
        return self.get_overview(user_id)

    def reroll_quest(self, user_id: str, quest_id: str) -> MagicPlaneswalkerOverview:
        """Mecánica clásica de MTG Arena: reemplaza una misión activa y mejora a 750 de Oro."""
        raw = self._ensure_profile(user_id)
        if int(raw.get("rerolls_available", 0)) < 1:
            raise ValueError("Ya utilizaste tu cambio de misión diaria (Reroll) disponible.")

        for q in raw["quests"]:
            if q["quest_id"] == quest_id:
                if q["completed"] or q["claimed"]:
                    raise ValueError("No puedes cambiar una misión que ya fue completada.")
                q["description"] = "Ataca con 15 criaturas en combate (Misión Mejorada)"
                q["metric"] = "creatures_attacked"
                q["target"] = 15
                q["current"] = 0
                q["reward_gold"] = 750
                raw["rerolls_available"] = int(raw["rerolls_available"]) - 1
                self._save_state()
                return self.get_overview(user_id)
        raise LookupError("Misión diaria de Magic no encontrada.")

    def _add_mastery_xp(self, raw: dict, xp_amount: int) -> int:
        sm = raw["set_mastery"]
        tiers_gained = 0
        if int(sm["tier"]) >= MAX_MASTERY_TIER:
            return 0
        sm["xp"] = int(sm["xp"]) + xp_amount
        while int(sm["tier"]) < MAX_MASTERY_TIER and int(sm["xp"]) >= MASTERY_XP_PER_TIER:
            sm["xp"] -= MASTERY_XP_PER_TIER
            sm["tier"] = int(sm["tier"]) + 1
            tiers_gained += 1
            tier = int(sm["tier"])
            raw["wallet"]["gold"] += 400 if sm["is_mastery_pass_unlocked"] else 200
            sm["mastery_orbs"] = int(sm["mastery_orbs"]) + 1
            if sm["is_mastery_pass_unlocked"] and tier % 3 == 0:
                raw["wallet"]["gems"] += 100
                raw["wallet"]["wildcards"]["R"] += 1
        return tiers_gained

    def claim_quest_reward(self, user_id: str, quest_id: str) -> dict:
        raw = self._ensure_profile(user_id)
        for q in raw["quests"]:
            if q["quest_id"] == quest_id:
                if not q["completed"]:
                    raise ValueError("La misión aún no está completada.")
                if q["claimed"]:
                    raise ValueError("La recompensa de esta misión ya fue reclamada.")
                q["claimed"] = True
                gold_gain = int(q["reward_gold"])
                raw["wallet"]["gold"] += gold_gain
                tiers = self._add_mastery_xp(raw, int(q["reward_mastery_xp"]))
                self._save_state()
                return {
                    "quest_id": quest_id,
                    "gold_awarded": gold_gain,
                    "mastery_xp_awarded": int(q["reward_mastery_xp"]),
                    "mastery_tiers_gained": tiers,
                    "wallet": raw["wallet"],
                }
        raise LookupError("Misión diaria de Magic no encontrada.")

    def record_match_progress(
        self,
        user_id: str,
        *,
        outcome: str,
        spells_cast: int = 5,
        lands_played: int = 4,
        creatures_attacked: int = 3,
    ) -> dict:
        raw = self._ensure_profile(user_id)
        prev_level = int(raw["spark_level"])

        if outcome == "win":
            raw["current_win_streak"] = int(raw.get("current_win_streak", 0)) + 1
            spark_xp_gained = 320
            mastery_xp_gained = 500
            gold_gained = 250
        elif outcome == "draw":
            raw["current_win_streak"] = 0
            spark_xp_gained = 160
            mastery_xp_gained = 250
            gold_gained = 100
        else:
            raw["current_win_streak"] = 0
            spark_xp_gained = 110
            mastery_xp_gained = 150
            gold_gained = 50

        raw["wallet"]["gold"] += gold_gained

        newly_completed_quests: list[str] = []
        for q in raw["quests"]:
            if q["completed"]:
                continue
            m = q["metric"]
            if m == "spells_cast":
                q["current"] = min(q["target"], int(q["current"]) + int(spells_cast))
            elif m == "lands_played":
                q["current"] = min(q["target"], int(q["current"]) + int(lands_played))
            elif m == "creatures_attacked":
                q["current"] = min(q["target"], int(q["current"]) + int(creatures_attacked))
            elif m == "matches_won" and outcome == "win":
                q["current"] = min(q["target"], int(q["current"]) + 1)
            if int(q["current"]) >= int(q["target"]):
                q["completed"] = True
                newly_completed_quests.append(q["quest_id"])

        levels_gained = 0
        level_up_gold = 0
        if int(raw["spark_level"]) < MAX_SPARK_LEVEL:
            raw["spark_xp"] = int(raw["spark_xp"]) + spark_xp_gained
            while (
                int(raw["spark_level"]) < MAX_SPARK_LEVEL
                and int(raw["spark_xp"]) >= int(raw["xp_to_next_level"])
            ):
                raw["spark_xp"] -= int(raw["xp_to_next_level"])
                raw["spark_level"] = int(raw["spark_level"]) + 1
                levels_gained += 1
                new_lvl = int(raw["spark_level"])
                raw["xp_to_next_level"] = _spark_xp_needed(new_lvl)
                bonus_gold = 500 if new_lvl % 5 == 0 else 200
                level_up_gold += bonus_gold
                raw["wallet"]["gold"] += bonus_gold
                if new_lvl % 3 == 0:
                    raw["wallet"]["wildcards"]["U"] += 1
                if new_lvl % 5 == 0:
                    raw["wallet"]["wildcards"]["R"] += 1

        new_level = int(raw["spark_level"])
        newly_unlocked_features = [
            title
            for _key, title, req_lvl in _MAGIC_FEATURE_RULES
            if prev_level < req_lvl <= new_level
        ]
        newly_unlocked_avatars = [
            a["name"]
            for a in _PLANESWALKER_CATALOG
            if prev_level < int(a["unlock_level"]) <= new_level
        ]

        mastery_tiers_gained = self._add_mastery_xp(raw, mastery_xp_gained)
        self._save_state()

        return {
            "spark_xp_gained": spark_xp_gained,
            "levels_gained": levels_gained,
            "level_up_gold": level_up_gold,
            "mastery_xp_gained": mastery_xp_gained,
            "mastery_tiers_gained": mastery_tiers_gained,
            "newly_completed_quests": newly_completed_quests,
            "newly_unlocked_features": newly_unlocked_features,
            "newly_unlocked_avatars": newly_unlocked_avatars,
            "overview": self.get_overview(user_id).model_dump(mode="json"),
        }