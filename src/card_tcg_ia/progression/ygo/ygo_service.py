from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from card_tcg_ia.progression.legality_guard import validate_deck_legality
from card_tcg_ia.progression.ygo.models import (
    CharacterProgress,
    FeatureUnlockStatus,
    StageMissionProgress,
    YgoFeatureKey,
    YgoWallet,
    YgoWorldOverview,
)

MAX_STAGE = 30
MAX_CHARACTER_LEVEL = 45

_CHARACTER_CATALOG: list[dict] = [
    {
        "character_id": "yami_yugi",
        "name": "Yami Yugi",
        "unlock_stage": 1,
        "starter_skill": "Power of Dark",
        "level_skills": {4: "Sorcery Conduit", 13: "Balance", 20: "Destiny Draw"},
    },
    {
        "character_id": "seto_kaiba",
        "name": "Seto Kaiba",
        "unlock_stage": 1,
        "starter_skill": "Peak Performance",
        "level_skills": {4: "Holy Guard", 13: "Heavy Starter", 20: "Beatdown"},
    },
    {
        "character_id": "joey_wheeler",
        "name": "Joey Wheeler",
        "unlock_stage": 3,
        "starter_skill": "Grit",
        "level_skills": {4: "LP Boost Alpha", 13: "Roll 'n' Boost", 20: "Last Gamble"},
    },
    {
        "character_id": "mai_valentine",
        "name": "Mai Valentine",
        "unlock_stage": 5,
        "starter_skill": "Aroma Strategy",
        "level_skills": {4: "Harpies' Hunting Ground", 13: "Flight of the Harpies", 20: "Harpies' Last Will"},
    },
]

_FEATURE_UNLOCK_RULES: list[tuple[YgoFeatureKey, str, int]] = [
    ("casual_duels", "Duelos Casual Online", 1),
    ("gate_lv10", "Portal de Duelistas Legendarios (Nv. 10-20)", 1),
    ("card_shop_boxes", "Tienda de Cajas y Sobres (Duel Monsters)", 1),
    ("gate_lv30", "Portal Nv. 30", 3),
    ("extra_deck_slots", "Ranuras Extra de Mazo DM", 3),
    ("ranked_pvp", "Duelos Clasificatorios (Ranked PvP -> King of Games)", 4),
    ("card_trader", "Cambiacartas (Card Trader) & Vitrina", 6),
    ("gate_lv40_bosses", "Jefes de Portal Nv. 40 (Recompensas SR/UR)", 10),
    ("kc_cup_events", "Eventos Competitivos Estilo KC Cup", 10),
]


def _xp_needed_for_level(level: int) -> int:
    return 100 + (level - 1) * 50


def _build_missions_for_stage(stage: int) -> list[StageMissionProgress]:
    return [
        StageMissionProgress(
            mission_id=f"st{stage}-duels",
            description=f"Juega {stage + 1} duelos en Yu-Gi-Oh! Duel Monsters",
            metric="duels_played",
            target=stage + 1,
            reward_gems=20 + stage * 5,
        ),
        StageMissionProgress(
            mission_id=f"st{stage}-wins",
            description=f"Gana {max(1, stage)} duelo(s) en Duel World",
            metric="duels_won",
            target=max(1, stage),
            reward_gems=30 + stage * 5,
        ),
        StageMissionProgress(
            mission_id=f"st{stage}-cards",
            description=f"Juega o invoca {3 + stage * 2} cartas en duelos",
            metric="cards_played",
            target=3 + stage * 2,
            reward_gems=25 + stage * 5,
        ),
    ]


class YgoProgressionService:
    """Gestiona Fases (Stages), Duelistas Legendarios, Skills, Billetera y Desbloqueos de Yu-Gi-Oh!"""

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
        """Valida legalidad de cartas (banned/rotated/copias) antes de persistir un mazo DM."""
        if legality_lookup is None:
            return
        validate_deck_legality(
            tcg_id="duel_monsters",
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
            chars: dict[str, dict] = {}
            for spec in _CHARACTER_CATALOG:
                is_unlocked = spec["unlock_stage"] <= 1
                starter = spec["starter_skill"]
                chars[spec["character_id"]] = CharacterProgress(
                    character_id=spec["character_id"],
                    name=spec["name"],
                    unlocked=is_unlocked,
                    unlock_stage=spec["unlock_stage"],
                    level=1,
                    max_level=MAX_CHARACTER_LEVEL,
                    xp=0,
                    xp_to_next_level=_xp_needed_for_level(1),
                    unlocked_skills=[starter] if is_unlocked else [],
                    equipped_skill=starter if is_unlocked else None,
                ).model_dump(mode="json")

            self._profiles[user_id] = {
                "stage": 1,
                "active_character_id": "yami_yugi",
                "current_win_streak": 0,
                "wallet": YgoWallet().model_dump(mode="json"),
                "missions": [m.model_dump(mode="json") for m in _build_missions_for_stage(1)],
                "characters": chars,
            }
            self._save_state()
        return self._profiles[user_id]

    def _compute_features(self, stage: int) -> list[FeatureUnlockStatus]:
        return [
            FeatureUnlockStatus(
                feature=key,
                title=title,
                required_stage=req_stage,
                unlocked=stage >= req_stage,
            )
            for key, title, req_stage in _FEATURE_UNLOCK_RULES
        ]

    def is_feature_unlocked(self, user_id: str, feature: YgoFeatureKey) -> bool:
        raw = self._ensure_profile(user_id)
        stage = int(raw["stage"])
        for key, _title, req_stage in _FEATURE_UNLOCK_RULES:
            if key == feature:
                return stage >= req_stage
        return False

    def get_world_overview(self, user_id: str) -> YgoWorldOverview:
        raw = self._ensure_profile(user_id)
        stage = int(raw["stage"])
        missions = [StageMissionProgress.model_validate(m) for m in raw["missions"]]
        characters = [
            CharacterProgress.model_validate(c) for c in raw["characters"].values()
        ]
        can_advance = stage < MAX_STAGE and all(m.completed for m in missions)
        return YgoWorldOverview(
            stage=stage,
            max_stage=MAX_STAGE,
            active_character_id=raw["active_character_id"],
            current_win_streak=int(raw.get("current_win_streak", 0)),
            wallet=YgoWallet.model_validate(raw["wallet"]),
            missions=missions,
            can_advance_stage=can_advance,
            characters=characters,
            features=self._compute_features(stage),
        )

    def select_character(self, user_id: str, character_id: str) -> YgoWorldOverview:
        raw = self._ensure_profile(user_id)
        char_data = raw["characters"].get(character_id)
        if not char_data:
            raise LookupError("El duelista legendario indicado no existe.")
        if not char_data["unlocked"]:
            raise PermissionError(
                f"Este duelista se desbloquea al alcanzar la Fase {char_data['unlock_stage']}."
            )
        raw["active_character_id"] = character_id
        self._save_state()
        return self.get_world_overview(user_id)

    def equip_skill(self, user_id: str, character_id: str, skill_name: str) -> YgoWorldOverview:
        raw = self._ensure_profile(user_id)
        char_data = raw["characters"].get(character_id)
        if not char_data:
            raise LookupError("El duelista legendario indicado no existe.")
        if not char_data["unlocked"]:
            raise PermissionError("El duelista aún no está desbloqueado.")
        if skill_name not in char_data["unlocked_skills"]:
            raise ValueError("La habilidad indicada aún no ha sido desbloqueada por este personaje.")
        char_data["equipped_skill"] = skill_name
        self._save_state()
        return self.get_world_overview(user_id)

    def claim_mission_reward(self, user_id: str, mission_id: str) -> dict:
        raw = self._ensure_profile(user_id)
        for m in raw["missions"]:
            if m["mission_id"] == mission_id:
                if not m["completed"]:
                    raise ValueError("La misión aún no está completada.")
                if m["claimed"]:
                    raise ValueError("La recompensa de esta misión ya fue reclamada.")
                m["claimed"] = True
                raw["wallet"]["gems"] += int(m["reward_gems"])
                self._save_state()
                return {
                    "mission_id": mission_id,
                    "gems_awarded": int(m["reward_gems"]),
                    "total_gems": raw["wallet"]["gems"],
                }
        raise LookupError("Misión de fase no encontrada.")

    def advance_stage(self, user_id: str) -> dict:
        raw = self._ensure_profile(user_id)
        current_stage = int(raw["stage"])
        if current_stage >= MAX_STAGE:
            raise ValueError("Ya alcanzaste la Fase máxima actual de Duel World.")
        if not all(m["completed"] for m in raw["missions"]):
            raise ValueError("Debes completar todas las misiones de la fase actual antes de avanzar.")

        auto_claimed_gems = 0
        for m in raw["missions"]:
            if m["completed"] and not m["claimed"]:
                m["claimed"] = True
                auto_claimed_gems += int(m["reward_gems"])

        new_stage = current_stage + 1
        stage_bonus_gems = 50
        raw["stage"] = new_stage
        raw["wallet"]["gems"] += auto_claimed_gems + stage_bonus_gems
        raw["wallet"]["gate_keys"] += 15
        raw["missions"] = [m.model_dump(mode="json") for m in _build_missions_for_stage(new_stage)]

        newly_unlocked_characters: list[str] = []
        for spec in _CHARACTER_CATALOG:
            cid = spec["character_id"]
            c_state = raw["characters"][cid]
            if not c_state["unlocked"] and new_stage >= int(spec["unlock_stage"]):
                c_state["unlocked"] = True
                starter = spec["starter_skill"]
                if starter not in c_state["unlocked_skills"]:
                    c_state["unlocked_skills"].append(starter)
                c_state["equipped_skill"] = c_state["equipped_skill"] or starter
                newly_unlocked_characters.append(c_state["name"])

        newly_unlocked_features = [
            title
            for _key, title, req_stage in _FEATURE_UNLOCK_RULES
            if req_stage == new_stage
        ]

        self._save_state()
        return {
            "previous_stage": current_stage,
            "new_stage": new_stage,
            "gems_awarded": auto_claimed_gems + stage_bonus_gems,
            "newly_unlocked_characters": newly_unlocked_characters,
            "newly_unlocked_features": newly_unlocked_features,
            "overview": self.get_world_overview(user_id).model_dump(mode="json"),
        }

    def record_duel_progress(
        self,
        user_id: str,
        *,
        outcome: str,
        cards_played: int = 3,
        is_gate_duel: bool = False,
    ) -> dict:
        raw = self._ensure_profile(user_id)

        if outcome == "win":
            raw["current_win_streak"] = int(raw.get("current_win_streak", 0)) + 1
            xp_gained = 500
            gold_gained = 300
            keys_delta = -5 if is_gate_duel else 10
        elif outcome == "draw":
            raw["current_win_streak"] = 0
            xp_gained = 250
            gold_gained = 150
            keys_delta = -5 if is_gate_duel else 5
        else:
            raw["current_win_streak"] = 0
            xp_gained = 150
            gold_gained = 75
            keys_delta = -5 if is_gate_duel else 3

        if is_gate_duel and raw["wallet"]["gate_keys"] < 5:
            raise ValueError("No tienes suficientes Llaves de Portal para iniciar un duelo en el Portal.")

        raw["wallet"]["gold"] += gold_gained
        raw["wallet"]["gate_keys"] = max(0, raw["wallet"]["gate_keys"] + keys_delta)

        newly_completed_missions: list[str] = []
        for m in raw["missions"]:
            if m["completed"]:
                continue
            metric = m["metric"]
            if metric == "duels_played":
                m["current"] = min(m["target"], int(m["current"]) + 1)
            elif metric == "duels_won" and outcome == "win":
                m["current"] = min(m["target"], int(m["current"]) + 1)
            elif metric == "win_streak":
                m["current"] = min(m["target"], max(int(m["current"]), int(raw["current_win_streak"])))
            elif metric == "cards_played":
                m["current"] = min(m["target"], int(m["current"]) + int(cards_played))

            if int(m["current"]) >= int(m["target"]):
                m["completed"] = True
                newly_completed_missions.append(m["mission_id"])

        active_id = raw["active_character_id"]
        c_state = raw["characters"][active_id]
        spec = next(s for s in _CHARACTER_CATALOG if s["character_id"] == active_id)

        levels_gained = 0
        level_up_gems = 0
        unlocked_skills_now: list[str] = []

        if int(c_state["level"]) < MAX_CHARACTER_LEVEL:
            c_state["xp"] = int(c_state["xp"]) + xp_gained
            while (
                int(c_state["level"]) < MAX_CHARACTER_LEVEL
                and int(c_state["xp"]) >= int(c_state["xp_to_next_level"])
            ):
                c_state["xp"] -= int(c_state["xp_to_next_level"])
                c_state["level"] = int(c_state["level"]) + 1
                levels_gained += 1
                lvl = int(c_state["level"])
                c_state["xp_to_next_level"] = _xp_needed_for_level(lvl)

                reward_for_lvl = 50 if lvl % 5 == 0 else 25
                level_up_gems += reward_for_lvl
                raw["wallet"]["gems"] += reward_for_lvl
                if lvl == 10:
                    raw["wallet"]["tickets"]["SR"] += 1
                elif lvl == 25:
                    raw["wallet"]["tickets"]["UR"] += 1

                skill_unlocked = spec["level_skills"].get(lvl)
                if skill_unlocked and skill_unlocked not in c_state["unlocked_skills"]:
                    c_state["unlocked_skills"].append(skill_unlocked)
                    unlocked_skills_now.append(skill_unlocked)

        self._save_state()
        return {
            "xp_gained": xp_gained,
            "levels_gained": levels_gained,
            "level_up_gems": level_up_gems,
            "unlocked_skills": unlocked_skills_now,
            "newly_completed_missions": newly_completed_missions,
            "overview": self.get_world_overview(user_id).model_dump(mode="json"),
        }