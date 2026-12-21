from __future__ import annotations

from card_tcg_ia.progression.ygo.models import (
    AssessmentBreakdownItem,
    ChestRewardItem,
    DuelAssessmentRequest,
    DuelAssessmentResponse,
    YgoTrophyOverview,
    YgoTrophyStatus,
)
from card_tcg_ia.progression.ygo.ygo_service import YgoProgressionService

_YGO_TROPHY_CATALOG: list[dict] = [
    {
        "trophy_id": "first_ygo_win",
        "name": "Duelista Iniciado",
        "description": "Consigue tu primera victoria en Duel World (DM).",
        "rarity": "bronze",
        "reward_gems": 30,
        "granted_title": "Rookie Duelist",
    },
    {
        "trophy_id": "heart_of_the_cards",
        "name": "El Corazón de las Cartas",
        "description": "Logra una Victoria con Remontada (Comeback Victory).",
        "rarity": "gold",
        "reward_gems": 75,
        "granted_title": "Heart of the Cards",
    },
    {
        "trophy_id": "blue_eyes_crusher",
        "name": "Impacto de Ojos Azules",
        "description": "Inflige más de 3000 puntos de daño en un solo ataque.",
        "rarity": "silver",
        "reward_gems": 50,
        "granted_title": "Blue-Eyes Crusher",
    },
    {
        "trophy_id": "over_9999_damage",
        "name": "Destrucción Absoluta",
        "description": "Inflige más de 9999 puntos de daño en un solo golpe.",
        "rarity": "prismatic",
        "reward_gems": 150,
        "granted_title": "King of Destruction",
    },
    {
        "trophy_id": "untouchable_duelist",
        "name": "Duelo Perfecto",
        "description": "Gana un duelo sin recibir un solo punto de daño.",
        "rarity": "silver",
        "reward_gems": 50,
        "granted_title": "Untouchable Duelist",
    },
    {
        "trophy_id": "streak_5_wins",
        "name": "Racha de Leyenda",
        "description": "Alcanza una racha de 5 victorias consecutivas en Yu-Gi-Oh!",
        "rarity": "gold",
        "reward_gems": 100,
        "granted_title": "Unstoppable Pharaoh",
    },
    {
        "trophy_id": "stage_5_veteran",
        "name": "Veterano de Ciudad Batallas",
        "description": "Alcanza la Fase 5 o superior en Duel World (DM).",
        "rarity": "gold",
        "reward_gems": 100,
        "granted_title": "Battle City Finalist",
    },
]


def _compute_assessment_breakdown(payload: DuelAssessmentRequest) -> list[AssessmentBreakdownItem]:
    items: list[AssessmentBreakdownItem] = []

    if payload.outcome == "win":
        items.append(AssessmentBreakdownItem(label="Duel Victory", points=2000))
        if payload.turns_taken <= 4:
            items.append(AssessmentBreakdownItem(label="Quick Victory", points=2500))
        if payload.lp_remaining >= payload.starting_lp:
            items.append(AssessmentBreakdownItem(label="No Damage", points=500))
        elif payload.lp_remaining <= 100:
            items.append(AssessmentBreakdownItem(label="LP on the Brink", points=1000))
        elif payload.lp_remaining <= 1000:
            items.append(AssessmentBreakdownItem(label="Low LP", points=500))
        if payload.comeback_victory:
            items.append(AssessmentBreakdownItem(label="Comeback Victory", points=2500))
        if payload.deck_out_win:
            items.append(AssessmentBreakdownItem(label="Deck-Out Victory", points=2100))
    elif payload.outcome == "draw":
        items.append(AssessmentBreakdownItem(label="Duel Draw", points=1000))
    else:
        items.append(AssessmentBreakdownItem(label="Duel Loss", points=500))

    if payload.max_single_damage > 9999:
        items.append(AssessmentBreakdownItem(label="Over 9999 Damage!", points=3000))
    elif payload.max_single_damage > 5000:
        items.append(AssessmentBreakdownItem(label="Over 5000 Damage!", points=1800))
    elif payload.max_single_damage > 3000:
        items.append(AssessmentBreakdownItem(label="Over 3000 Damage!", points=500))

    if payload.spells_activated > 0:
        items.append(AssessmentBreakdownItem(label="Activated Spell", points=100))
    if payload.traps_activated > 0:
        items.append(AssessmentBreakdownItem(label="Activated Trap", points=100))
    if payload.special_summons > 0:
        items.append(AssessmentBreakdownItem(label="Performed Special Summon", points=100))
    if payload.tribute_summons > 0:
        items.append(AssessmentBreakdownItem(label="Performed Tribute Summon", points=300))
    if payload.prismatic_cards_played > 0:
        items.append(
            AssessmentBreakdownItem(
                label="Played Prismatic Cards",
                points=200 * payload.prismatic_cards_played,
            )
        )

    return items

def _generate_chest_rewards(chests_count: int) -> list[ChestRewardItem]:
    """Tabla determinista y balanceada por índice de cofre (1..8) estilo Duel Links."""
    reward_table: list[tuple[str, int, str | None, str]] = [
        ("gold", 500, None, "500 Oro"),
        ("gate_keys", 10, None, "10 Llaves de Portal"),
        ("gems", 5, None, "5 Gemas"),
        ("ticket", 1, "N", "1 Ticket Normal (N)"),
        ("gems", 10, None, "10 Gemas"),
        ("ticket", 1, "R", "1 Ticket Raro (R)"),
        ("ticket", 1, "SR", "1 Ticket Súper Raro (SR)"),
        ("gems", 25, None, "25 Gemas + Bonus Prisma"),
    ]
    rewards: list[ChestRewardItem] = []
    for idx in range(min(8, max(1, chests_count))):
        r_type, amount, rarity, label = reward_table[idx]
        rewards.append(
            ChestRewardItem(
                chest_index=idx + 1,
                reward_type=r_type,  # type: ignore[arg-type]
                amount=amount,
                ticket_rarity=rarity,  # type: ignore[arg-type]
                label=label,
            )
        )
    return rewards


class YgoAssessmentAndTrophyEngine:
    """Evalúa puntuación post-duelo, entrega cofres y desbloquea trofeos/títulos de Yu-Gi-Oh!"""

    def __init__(self, ygo_service: YgoProgressionService) -> None:
        self._ygo = ygo_service

    def _ensure_trophy_fields(self, raw_profile: dict) -> None:
        raw_profile.setdefault("unlocked_trophies", [])
        raw_profile.setdefault("unlocked_titles", ["Duelist"])
        raw_profile.setdefault("equipped_title", "Duelist")

    def get_trophies(self, user_id: str) -> YgoTrophyOverview:
        raw = self._ygo._ensure_profile(user_id)
        self._ensure_trophy_fields(raw)
        # Verificar trofeo pasivo por Fase >= 5 si aún no lo tenía
        if int(raw["stage"]) >= 5 and "stage_5_veteran" not in raw["unlocked_trophies"]:
            self._unlock_single_trophy(raw, "stage_5_veteran")
            self._ygo._save_state()

        unlocked_set = set(raw["unlocked_trophies"])
        statuses = [
            YgoTrophyStatus(
                trophy_id=spec["trophy_id"],
                name=spec["name"],
                description=spec["description"],
                rarity=spec["rarity"],
                reward_gems=spec["reward_gems"],
                granted_title=spec["granted_title"],
                unlocked=spec["trophy_id"] in unlocked_set,
            )
            for spec in _YGO_TROPHY_CATALOG
        ]
        return YgoTrophyOverview(
            equipped_title=raw.get("equipped_title"),
            unlocked_titles=list(raw.get("unlocked_titles", [])),
            total_unlocked=len(unlocked_set),
            total_trophies=len(_YGO_TROPHY_CATALOG),
            trophies=statuses,
        )

    def equip_title(self, user_id: str, title: str) -> YgoTrophyOverview:
        raw = self._ygo._ensure_profile(user_id)
        self._ensure_trophy_fields(raw)
        clean = title.strip()
        if clean not in raw["unlocked_titles"]:
            raise ValueError("El título indicado aún no ha sido desbloqueado.")
        raw["equipped_title"] = clean
        self._ygo._save_state()
        return self.get_trophies(user_id)

    def _unlock_single_trophy(self, raw_profile: dict, trophy_id: str) -> YgoTrophyStatus | None:
        if trophy_id in raw_profile["unlocked_trophies"]:
            return None
        spec = next((t for t in _YGO_TROPHY_CATALOG if t["trophy_id"] == trophy_id), None)
        if not spec:
            return None
        raw_profile["unlocked_trophies"].append(trophy_id)
        raw_profile["wallet"]["gems"] += int(spec["reward_gems"])
        if spec["granted_title"] not in raw_profile["unlocked_titles"]:
            raw_profile["unlocked_titles"].append(spec["granted_title"])
        return YgoTrophyStatus(
            trophy_id=spec["trophy_id"],
            name=spec["name"],
            description=spec["description"],
            rarity=spec["rarity"],
            reward_gems=spec["reward_gems"],
            granted_title=spec["granted_title"],
            unlocked=True,
        )

    def evaluate_duel(self, user_id: str, payload: DuelAssessmentRequest) -> DuelAssessmentResponse:
        # 1. Registrar progreso base de duelo (misiones, XP de personaje, racha y llaves)
        duel_prog = self._ygo.record_duel_progress(
            user_id,
            outcome=payload.outcome,
            cards_played=payload.cards_played,
            is_gate_duel=payload.is_gate_duel,
        )
        raw = self._ygo._ensure_profile(user_id)
        self._ensure_trophy_fields(raw)

        # 2. Calcular desglose de puntos y cofres (1 cofre cada 1000 pts, tope 8)
        breakdown = _compute_assessment_breakdown(payload)
        total_score = sum(b.points for b in breakdown)
        chests_earned = min(8, max(1, total_score // 1000))
        rewards = _generate_chest_rewards(chests_earned)

        # 3. Depositar cofres en la billetera
        wallet = raw["wallet"]
        for r in rewards:
            if r.reward_type == "gems":
                wallet["gems"] += r.amount
            elif r.reward_type == "gold":
                wallet["gold"] += r.amount
            elif r.reward_type == "gate_keys":
                wallet["gate_keys"] += r.amount
            elif r.reward_type == "ticket" and r.ticket_rarity:
                wallet["tickets"][r.ticket_rarity] += r.amount

        # 4. Evaluar trofeos desbloqueables
        candidates: list[str] = []
        if payload.outcome == "win":
            candidates.append("first_ygo_win")
            if payload.comeback_victory:
                candidates.append("heart_of_the_cards")
            if payload.lp_remaining >= payload.starting_lp:
                candidates.append("untouchable_duelist")
        if payload.max_single_damage > 3000:
            candidates.append("blue_eyes_crusher")
        if payload.max_single_damage > 9999:
            candidates.append("over_9999_damage")
        if int(raw.get("current_win_streak", 0)) >= 5:
            candidates.append("streak_5_wins")
        if int(raw.get("stage", 1)) >= 5:
            candidates.append("stage_5_veteran")

        newly_unlocked: list[YgoTrophyStatus] = []
        for tid in candidates:
            unlocked_obj = self._unlock_single_trophy(raw, tid)
            if unlocked_obj is not None:
                newly_unlocked.append(unlocked_obj)

        self._ygo._save_state()
        # Refrescar overview dentro de duel_progress con la billetera actualizada por cofres/trofeos
        duel_prog["overview"] = self._ygo.get_world_overview(user_id).model_dump(mode="json")

        return DuelAssessmentResponse(
            total_score=total_score,
            chests_earned=chests_earned,
            breakdown=breakdown,
            rewards=rewards,
            newly_unlocked_trophies=newly_unlocked,
            duel_progress=duel_prog,
        )