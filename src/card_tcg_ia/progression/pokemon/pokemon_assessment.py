# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
﻿from __future__ import annotations

from card_tcg_ia.progression.pokemon.pokemon_models import (
    PokemonEmblemOverview,
    PokemonEmblemStatus,
    PokemonMatchEvaluationRequest,
    PokemonMatchEvaluationResponse,
    PokemonPodReward,
    PokemonScoreItem,
)
from card_tcg_ia.progression.pokemon.pokemon_service import PokemonProgressionService

_POKEMON_EMBLEM_CATALOG: list[dict] = [
    {
        "emblem_id": "first_pkm_win",
        "name": "Medalla Inicio",
        "description": "Consigue tu primera victoria en Pokémon TCG.",
        "rarity": "bronze",
        "reward_crystals": 50,
        "granted_title": "Rising Trainer",
    },
    {
        "emblem_id": "clean_sweep_prizes",
        "name": "Barrida Impecable",
        "description": "Gana una partida sin que el rival tome ninguna carta de Premio.",
        "rarity": "gold",
        "reward_crystals": 100,
        "granted_title": "Flawless Gym Leader",
    },
    {
        "emblem_id": "ex_hunter",
        "name": "Cazador de Pokémon ex",
        "description": "Derrota 2 o más Pokémon ex en una misma partida.",
        "rarity": "silver",
        "reward_crystals": 80,
        "granted_title": "EX Hunter",
    },
    {
        "emblem_id": "tera_heavy_hitter",
        "name": "Impacto Teracristal",
        "description": "Inflige 300 o más puntos de daño con un solo ataque.",
        "rarity": "master_ball",
        "reward_crystals": 150,
        "granted_title": "Tera Striker",
    },
    {
        "emblem_id": "evolution_master",
        "name": "Maestro de la Evolución",
        "description": "Evoluciona 3 o más Pokémon durante una partida.",
        "rarity": "silver",
        "reward_crystals": 75,
        "granted_title": "Evolution Specialist",
    },
    {
        "emblem_id": "champion_streak_5",
        "name": "Racha de la Liga",
        "description": "Alcanza una racha de 5 victorias consecutivas en Pokémon TCG.",
        "rarity": "gold",
        "reward_crystals": 120,
        "granted_title": "League Champion",
    },
    {
        "emblem_id": "elite_trainer_lv10",
        "name": "Entrenador Élite",
        "description": "Alcanza el Nivel de Entrenador 10 o superior.",
        "rarity": "master_ball",
        "reward_crystals": 150,
        "granted_title": "Ace Trainer",
    },
]


def _compute_pokemon_score_breakdown(
    payload: PokemonMatchEvaluationRequest,
) -> list[PokemonScoreItem]:
    items: list[PokemonScoreItem] = []

    if payload.outcome == "win":
        items.append(PokemonScoreItem(label="Match Victory", points=2000))
        if payload.turns_taken <= 5:
            items.append(PokemonScoreItem(label="Swift Victory", points=1000))
        if payload.opponent_prizes_taken == 0:
            items.append(PokemonScoreItem(label="Shutout (0 Opponent Prizes)", points=1000))
    elif payload.outcome == "draw":
        items.append(PokemonScoreItem(label="Match Draw", points=1000))
    else:
        items.append(PokemonScoreItem(label="Match Completed", points=500))

    if payload.prizes_taken > 0:
        items.append(
            PokemonScoreItem(
                label=f"Prize Cards Taken ({payload.prizes_taken})",
                points=payload.prizes_taken * 200,
            )
        )
    if payload.ex_pokemon_koed > 0:
        items.append(
            PokemonScoreItem(
                label=f"Pokémon ex Knockouts ({payload.ex_pokemon_koed})",
                points=payload.ex_pokemon_koed * 400,
            )
        )
    if payload.max_single_attack_damage >= 300:
        items.append(PokemonScoreItem(label="300+ Massive Attack Damage!", points=1200))
    elif payload.max_single_attack_damage >= 200:
        items.append(PokemonScoreItem(label="200+ Heavy Attack Damage", points=600))

    if payload.weakness_exploited:
        items.append(PokemonScoreItem(label="Weakness Exploited (x2)", points=400))
    if payload.evolutions_played > 0:
        items.append(
            PokemonScoreItem(
                label="Evolutions Played",
                points=min(600, payload.evolutions_played * 150),
            )
        )
    if payload.supporters_played > 0:
        items.append(PokemonScoreItem(label="Supporter Strategy", points=200))

    return items


def _generate_pod_rewards(pods_count: int) -> list[PokemonPodReward]:
    """Hasta 6 Cápsulas de Recompensa (1 por cada 1000 pts, equivalente a las 6 cartas de Premio)."""
    pod_table: list[tuple[str, int, str]] = [
        ("trade_credits", 50, "50 Trade Credits"),
        ("pack_hourglasses", 2, "2 Pack Hourglasses"),
        ("crystals", 15, "15 Crystals"),
        ("trade_credits", 100, "100 Trade Credits"),
        ("pack_hourglasses", 4, "4 Pack Hourglasses"),
        ("crystals", 35, "35 Crystals + Prize Bonus"),
    ]
    rewards: list[PokemonPodReward] = []
    for idx in range(min(6, max(1, pods_count))):
        r_type, amount, label = pod_table[idx]
        rewards.append(
            PokemonPodReward(
                pod_index=idx + 1,
                reward_type=r_type,  # type: ignore[arg-type]
                amount=amount,
                label=label,
            )
        )
    return rewards


class PokemonAssessmentAndEmblemEngine:
    """Evalúa métricas post-partida de Pokémon TCG, reparte cápsulas y desbloquea emblemas/títulos."""

    def __init__(self, pkm_service: PokemonProgressionService) -> None:
        self._pkm = pkm_service

    def _ensure_emblem_fields(self, raw_profile: dict) -> None:
        raw_profile.setdefault("unlocked_emblems", [])
        raw_profile.setdefault("unlocked_titles", ["Rookie Trainer"])
        raw_profile.setdefault("equipped_title", "Rookie Trainer")

    def _unlock_single_emblem(self, raw_profile: dict, emblem_id: str) -> PokemonEmblemStatus | None:
        if emblem_id in raw_profile["unlocked_emblems"]:
            return None
        spec = next((e for e in _POKEMON_EMBLEM_CATALOG if e["emblem_id"] == emblem_id), None)
        if not spec:
            return None
        raw_profile["unlocked_emblems"].append(emblem_id)
        raw_profile["wallet"]["crystals"] += int(spec["reward_crystals"])
        if spec["granted_title"] not in raw_profile["unlocked_titles"]:
            raw_profile["unlocked_titles"].append(spec["granted_title"])
        return PokemonEmblemStatus(
            emblem_id=spec["emblem_id"],
            name=spec["name"],
            description=spec["description"],
            rarity=spec["rarity"],
            reward_crystals=spec["reward_crystals"],
            granted_title=spec["granted_title"],
            unlocked=True,
        )

    def get_emblems(self, user_id: str) -> PokemonEmblemOverview:
        raw = self._pkm._ensure_profile(user_id)
        self._ensure_emblem_fields(raw)
        if int(raw["trainer_level"]) >= 10 and "elite_trainer_lv10" not in raw["unlocked_emblems"]:
            self._unlock_single_emblem(raw, "elite_trainer_lv10")
            self._pkm._save_state()

        unlocked_set = set(raw["unlocked_emblems"])
        items = [
            PokemonEmblemStatus(
                emblem_id=spec["emblem_id"],
                name=spec["name"],
                description=spec["description"],
                rarity=spec["rarity"],
                reward_crystals=spec["reward_crystals"],
                granted_title=spec["granted_title"],
                unlocked=spec["emblem_id"] in unlocked_set,
            )
            for spec in _POKEMON_EMBLEM_CATALOG
        ]
        return PokemonEmblemOverview(
            equipped_title=raw["equipped_title"],
            unlocked_titles=list(raw["unlocked_titles"]),
            total_unlocked=len(unlocked_set),
            total_emblems=len(_POKEMON_EMBLEM_CATALOG),
            emblems=items,
        )

    def equip_title(self, user_id: str, title: str) -> PokemonEmblemOverview:
        raw = self._pkm._ensure_profile(user_id)
        self._ensure_emblem_fields(raw)
        clean = title.strip()
        if clean not in raw["unlocked_titles"]:
            raise ValueError("El título de Entrenador indicado aún no está desbloqueado.")
        raw["equipped_title"] = clean
        self._pkm._save_state()
        return self.get_emblems(user_id)

    def evaluate_match(
        self, user_id: str, payload: PokemonMatchEvaluationRequest
    ) -> PokemonMatchEvaluationResponse:
        # 1. Registrar progreso base (XP de entrenador, Pase de Batalla y misiones)
        match_prog = self._pkm.record_match_progress(
            user_id,
            outcome=payload.outcome,
            prizes_taken=payload.prizes_taken,
            evolutions_played=payload.evolutions_played,
            kos_scored=payload.kos_scored,
        )
        raw = self._pkm._ensure_profile(user_id)
        self._ensure_emblem_fields(raw)

        # 2. Calcular desglose y cápsulas de recompensa (1 a 6 pods)
        breakdown = _compute_pokemon_score_breakdown(payload)
        total_score = sum(b.points for b in breakdown)
        pods_earned = min(6, max(1, total_score // 1000))
        rewards = _generate_pod_rewards(pods_earned)

        # 3. Acreditar recompensas en billetera
        wallet = raw["wallet"]
        for r in rewards:
            wallet[r.reward_type] += r.amount

        # 4. Evaluar emblemas desbloqueados
        candidates: list[str] = []
        if payload.outcome == "win":
            candidates.append("first_pkm_win")
            if payload.opponent_prizes_taken == 0:
                candidates.append("clean_sweep_prizes")
        if payload.ex_pokemon_koed >= 2:
            candidates.append("ex_hunter")
        if payload.max_single_attack_damage >= 300:
            candidates.append("tera_heavy_hitter")
        if payload.evolutions_played >= 3:
            candidates.append("evolution_master")
        if int(raw.get("current_win_streak", 0)) >= 5:
            candidates.append("champion_streak_5")
        if int(raw.get("trainer_level", 1)) >= 10:
            candidates.append("elite_trainer_lv10")

        newly_unlocked: list[PokemonEmblemStatus] = []
        for eid in candidates:
            unlocked = self._unlock_single_emblem(raw, eid)
            if unlocked is not None:
                newly_unlocked.append(unlocked)

        self._pkm._save_state()
        match_prog["overview"] = self._pkm.get_trainer_overview(user_id).model_dump(mode="json")

        return PokemonMatchEvaluationResponse(
            total_score=total_score,
            reward_pods_earned=pods_earned,
            breakdown=breakdown,
            rewards=rewards,
            newly_unlocked_emblems=newly_unlocked,
            match_progress=match_prog,
        )