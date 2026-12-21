# free signals: https://194-242-56-10.sslip.io/m/gh
﻿from __future__ import annotations

from card_tcg_ia.progression.magic.magic_models import (
    MagicAchievementOverview,
    MagicAchievementStatus,
    MagicDailyWinReward,
    MagicMatchEvaluationRequest,
    MagicMatchEvaluationResponse,
    MagicScoreItem,
    MagicWildcardRarity,
)
from card_tcg_ia.progression.magic.magic_service import MagicProgressionService

# Tabla oficial de recompensas por las 15 victorias diarias en MTG Arena:
# (oro, mastery_xp, entrega_icr)
_DAILY_WIN_TABLE: dict[int, tuple[int, int, bool]] = {
    1: (250, 25, False),
    2: (100, 25, False),
    3: (100, 25, False),
    4: (100, 25, False),
    5: (0, 25, True),
    6: (50, 25, False),
    7: (0, 25, True),
    8: (50, 25, False),
    9: (0, 25, True),
    10: (50, 25, False),
    11: (0, 0, True),
    12: (25, 0, False),
    13: (0, 0, True),
    14: (25, 0, False),
    15: (0, 0, True),
}

_ICR_POOL: list[tuple[str, MagicWildcardRarity]] = [
    ("mtg-lightning-strike", "U"),
    ("mtg-go-for-the-throat", "U"),
    ("mtg-counterspell", "U"),
    ("mtg-wrath-of-god", "R"),
    ("mtg-sheoldred-apocalypse", "M"),
]

_MAGIC_ACHIEVEMENT_CATALOG: list[dict] = [
    {
        "achievement_id": "spark_ignited",
        "name": "Spark Ignited",
        "category": "Welcome to MTG Arena",
        "description": "Consigue tu primera victoria como Planeswalker.",
        "tier": "spark",
        "reward_gold": 200,
        "reward_gems": 0,
        "granted_title": "Spark Ignited",
    },
    {
        "achievement_id": "mill_icious",
        "name": "Mill-icious",
        "category": "Advanced Achievements",
        "description": "Gana una partida haciendo que el oponente robe de una biblioteca vacía.",
        "tier": "gold",
        "reward_gold": 400,
        "reward_gems": 50,
        "granted_title": "Mind Sculptor",
    },
    {
        "achievement_id": "compleat_victory",
        "name": "Compleat Victory",
        "category": "Advanced Achievements",
        "description": "Gana una partida aplicando 10 o más contadores de Veneno.",
        "tier": "gold",
        "reward_gold": 400,
        "reward_gems": 50,
        "granted_title": "Phyrexian Compleat",
    },
    {
        "achievement_id": "arcane_assault",
        "name": "Arcane Assault",
        "category": "Color Mastery: Red/Blue",
        "description": "Lanza 6 o más hechizos en un solo turno.",
        "tier": "silver",
        "reward_gold": 300,
        "reward_gems": 0,
        "granted_title": "Storm Mage",
    },
    {
        "achievement_id": "going_ultimate",
        "name": "Going Ultimate",
        "category": "Advanced Achievements",
        "description": "Activa una habilidad definitiva (Ultimate) de un Planeswalker y gana.",
        "tier": "mythic",
        "reward_gold": 500,
        "reward_gems": 100,
        "granted_title": "Oathbreaker",
    },
    {
        "achievement_id": "test_of_endurance",
        "name": "Test of Endurance",
        "category": "Color Mastery: White",
        "description": "Termina una partida ganada con 50 o más puntos de vida.",
        "tier": "silver",
        "reward_gold": 300,
        "reward_gems": 0,
        "granted_title": "Immortal Sun",
    },
    {
        "achievement_id": "a_party_of_none",
        "name": "A Party of None",
        "category": "Advanced Achievements",
        "description": "Gana una partida sin lanzar ni un solo hechizo de criatura.",
        "tier": "gold",
        "reward_gold": 400,
        "reward_gems": 50,
        "granted_title": "Archmage of Control",
    },
    {
        "achievement_id": "the_one_shot",
        "name": "The One-Shot",
        "category": "Color Mastery: Red",
        "description": "Inflige 20 o más puntos de daño que no sea de combate en un solo turno.",
        "tier": "mythic",
        "reward_gold": 500,
        "reward_gems": 100,
        "granted_title": "Pyromancer Prodigy",
    },
]


def _compute_magic_breakdown(payload: MagicMatchEvaluationRequest) -> list[MagicScoreItem]:
    items: list[MagicScoreItem] = []

    if payload.outcome == "win":
        items.append(MagicScoreItem(label="Planeswalker Victory", points=2000))
        if payload.turns_taken <= 5:
            items.append(MagicScoreItem(label="Aggro Tempo Victory", points=800))
        if payload.life_remaining >= 50:
            items.append(MagicScoreItem(label="50+ Life Lifegain Mastery", points=1000))
        elif payload.life_remaining >= 20:
            items.append(MagicScoreItem(label="Unscathed Planeswalker (20+ Life)", points=500))
        if payload.mill_victory:
            items.append(MagicScoreItem(label="Library Depletion (Mill Win)", points=1200))
        if payload.poison_victory:
            items.append(MagicScoreItem(label="10 Poison Counters (Compleat Win)", points=1200))
        if payload.creature_spells_cast == 0:
            items.append(MagicScoreItem(label="Creatureless Control Victory", points=900))
    elif payload.outcome == "draw":
        items.append(MagicScoreItem(label="Planar Stalemate (Draw)", points=1000))
    else:
        items.append(MagicScoreItem(label="Match Experience", points=500))

    if payload.max_spells_single_turn >= 6:
        items.append(MagicScoreItem(label="Spellslinger Storm (6+ Spells/Turn)", points=900))
    if payload.planeswalker_ultimates_used > 0:
        items.append(
            MagicScoreItem(
                label="Planeswalker Loyalty Ultimate",
                points=1000 * payload.planeswalker_ultimates_used,
            )
        )
    if payload.max_noncombat_damage_turn >= 20:
        items.append(MagicScoreItem(label="20+ Noncombat Burn Turn", points=1100))
    if payload.lands_played >= 5:
        items.append(MagicScoreItem(label="Mana Curve Discipline", points=300))

    return items


def _grade_for_score(score: int) -> str:
    if score >= 6000:
        return "Mythic"
    if score >= 4500:
        return "S"
    if score >= 3000:
        return "A"
    if score >= 1800:
        return "B"
    return "C"


class MagicAssessmentAndAchievementEngine:
    """Gestiona Rueda Diaria/Semanal (15 victorias + ICRs), evaluación táctica y logros de MTG Arena."""

    def __init__(self, mtg_service: MagicProgressionService) -> None:
        self._mtg = mtg_service

    def _ensure_achievement_fields(self, raw_profile: dict) -> None:
        raw_profile.setdefault("daily_wins", 0)
        raw_profile.setdefault("weekly_wins", 0)
        raw_profile.setdefault("unlocked_achievements", [])
        raw_profile.setdefault("unlocked_titles", ["Novice Planeswalker"])
        raw_profile.setdefault("equipped_title", "Novice Planeswalker")
        raw_profile.setdefault("pending_icrs", [])

    def _unlock_achievement(
        self, raw_profile: dict, achievement_id: str
    ) -> MagicAchievementStatus | None:
        if achievement_id in raw_profile["unlocked_achievements"]:
            return None
        spec = next(
            (a for a in _MAGIC_ACHIEVEMENT_CATALOG if a["achievement_id"] == achievement_id),
            None,
        )
        if not spec:
            return None
        raw_profile["unlocked_achievements"].append(achievement_id)
        raw_profile["wallet"]["gold"] += int(spec["reward_gold"])
        raw_profile["wallet"]["gems"] += int(spec.get("reward_gems", 0))
        if spec["granted_title"] not in raw_profile["unlocked_titles"]:
            raw_profile["unlocked_titles"].append(spec["granted_title"])
        return MagicAchievementStatus(
            achievement_id=spec["achievement_id"],
            name=spec["name"],
            category=spec["category"],
            description=spec["description"],
            tier=spec["tier"],
            reward_gold=spec["reward_gold"],
            reward_gems=spec.get("reward_gems", 0),
            granted_title=spec["granted_title"],
            unlocked=True,
        )

    def get_achievements(self, user_id: str) -> MagicAchievementOverview:
        raw = self._mtg._ensure_profile(user_id)
        self._ensure_achievement_fields(raw)
        unlocked_set = set(raw["unlocked_achievements"])
        statuses = [
            MagicAchievementStatus(
                achievement_id=spec["achievement_id"],
                name=spec["name"],
                category=spec["category"],
                description=spec["description"],
                tier=spec["tier"],
                reward_gold=spec["reward_gold"],
                reward_gems=spec.get("reward_gems", 0),
                granted_title=spec["granted_title"],
                unlocked=spec["achievement_id"] in unlocked_set,
            )
            for spec in _MAGIC_ACHIEVEMENT_CATALOG
        ]
        return MagicAchievementOverview(
            equipped_title=raw["equipped_title"],
            unlocked_titles=list(raw["unlocked_titles"]),
            daily_wins=int(raw["daily_wins"]),
            weekly_wins=int(raw["weekly_wins"]),
            total_unlocked=len(unlocked_set),
            total_achievements=len(_MAGIC_ACHIEVEMENT_CATALOG),
            achievements=statuses,
        )

    def equip_title(self, user_id: str, title: str) -> MagicAchievementOverview:
        raw = self._mtg._ensure_profile(user_id)
        self._ensure_achievement_fields(raw)
        clean = title.strip()
        if clean not in raw["unlocked_titles"]:
            raise ValueError("El título de Planeswalker indicado aún no ha sido desbloqueado.")
        raw["equipped_title"] = clean
        self._mtg._save_state()
        return self.get_achievements(user_id)

    def reset_daily_win_wheel(self, user_id: str) -> dict:
        raw = self._mtg._ensure_profile(user_id)
        self._ensure_achievement_fields(raw)
        raw["daily_wins"] = 0
        raw["rerolls_available"] = 1
        self._mtg._save_state()
        return {"daily_wins": 0, "rerolls_available": 1}

    def evaluate_match(
        self, user_id: str, payload: MagicMatchEvaluationRequest
    ) -> MagicMatchEvaluationResponse:
        # 1. Actualizar progreso base (Spark XP, misiones de color y Set Mastery base)
        match_prog = self._mtg.record_match_progress(
            user_id,
            outcome=payload.outcome,
            spells_cast=payload.spells_cast,
            lands_played=payload.lands_played,
            creatures_attacked=payload.creatures_attacked,
        )
        raw = self._mtg._ensure_profile(user_id)
        self._ensure_achievement_fields(raw)

        # 2. Procesar Rueda de 15 Victorias Diarias + 15 Semanales + ICRs
        wheel_reward: MagicDailyWinReward | None = None
        if payload.outcome == "win":
            d_gold = 0
            d_xp = 0
            icr_id: str | None = None
            icr_rarity: MagicWildcardRarity | None = None

            if int(raw["daily_wins"]) < 15:
                raw["daily_wins"] = int(raw["daily_wins"]) + 1
                win_num = int(raw["daily_wins"])
                d_gold, d_xp, grants_icr = _DAILY_WIN_TABLE[win_num]
                raw["wallet"]["gold"] += d_gold
                if grants_icr:
                    # Upgrade determinista en victoria 15 a Mítica/Rara, resto del pool ICR
                    pick_idx = (win_num // 3) % len(_ICR_POOL)
                    icr_id, icr_rarity = _ICR_POOL[pick_idx]
                    # Si ya existe colección de MTG-4 la acredita ahí; si no, la guarda para cuando se inicialice
                    if "collection" in raw:
                        raw["collection"][icr_id] = int(raw["collection"].get(icr_id, 0)) + 1
                    else:
                        raw["pending_icrs"].append(icr_id)

            if int(raw["weekly_wins"]) < 15:
                raw["weekly_wins"] = int(raw["weekly_wins"]) + 1
                d_xp += 250

            if d_xp > 0:
                self._mtg._add_mastery_xp(raw, d_xp)

            wheel_reward = MagicDailyWinReward(
                daily_win_number=int(raw["daily_wins"]),
                weekly_win_number=int(raw["weekly_wins"]),
                gold_awarded=d_gold,
                mastery_xp_awarded=d_xp,
                icr_card_id=icr_id,
                icr_rarity=icr_rarity,
            )

        # 3. Calcular puntuación táctica y calificación
        breakdown = _compute_magic_breakdown(payload)
        total_score = sum(b.points for b in breakdown)
        grade = _grade_for_score(total_score)

        # 4. Evaluar Logros estilo MTG Arena
        candidates: list[str] = []
        if payload.outcome == "win":
            candidates.append("spark_ignited")
            if payload.mill_victory:
                candidates.append("mill_icious")
            if payload.poison_victory:
                candidates.append("compleat_victory")
            if payload.planeswalker_ultimates_used >= 1:
                candidates.append("going_ultimate")
            if payload.life_remaining >= 50:
                candidates.append("test_of_endurance")
            if payload.creature_spells_cast == 0:
                candidates.append("a_party_of_none")

        if payload.max_spells_single_turn >= 6:
            candidates.append("arcane_assault")
        if payload.max_noncombat_damage_turn >= 20:
            candidates.append("the_one_shot")

        newly_unlocked: list[MagicAchievementStatus] = []
        for aid in candidates:
            unlocked = self._unlock_achievement(raw, aid)
            if unlocked is not None:
                newly_unlocked.append(unlocked)

        self._mtg._save_state()
        match_prog["overview"] = self._mtg.get_overview(user_id).model_dump(mode="json")

        return MagicMatchEvaluationResponse(
            total_score=total_score,
            planeswalker_grade=grade,  # type: ignore[arg-type]
            breakdown=breakdown,
            win_wheel_reward=wheel_reward,
            newly_unlocked_achievements=newly_unlocked,
            match_progress=match_prog,
        )