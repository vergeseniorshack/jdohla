from __future__ import annotations

import hashlib
import json
import math
import random
from collections import Counter
from typing import Any, Literal

from pydantic import BaseModel, Field

SupportedLabTCG = Literal["duel_monsters", "pokemon", "magic", "generic"]


class DeckCardSpec(BaseModel):
    card_id: str = Field(min_length=1, max_length=120)
    quantity: int = Field(default=1, ge=1, le=99)
    role: str = Field(
        default="other",
        max_length=32,
        description=(
            "starter, extender, engine, handtrap, board_breaker, garnet, "
            "basic_pokemon, evolution, supporter, item, energy, land, creature, spell, other"
        ),
    )
    cost: int = Field(default=1, ge=0, le=20)
    is_key_card: bool = False


class HypergeometricQuery(BaseModel):
    label: str = Field(default="target", min_length=1, max_length=80)
    population_size: int = Field(ge=1, le=500)
    success_states: int = Field(ge=0, le=500)
    sample_size: int = Field(ge=0, le=500)
    min_successes: int = Field(default=1, ge=0, le=500)
    max_successes: int | None = Field(default=None, ge=0, le=500)


class TargetGroupSpec(BaseModel):
    label: str = Field(min_length=1, max_length=80)
    role: str | None = None
    card_ids: list[str] = Field(default_factory=list)
    min_copies: int = Field(default=1, ge=0, le=60)
    max_copies: int | None = Field(default=None, ge=0, le=60)
    sample_size: int | None = Field(default=None, ge=1, le=60)


def hypergeometric_probability(
    *,
    population_size: int,
    success_states: int,
    sample_size: int,
    min_successes: int = 1,
    max_successes: int | None = None,
) -> float:
    """
    Calcula la probabilidad hipergeométrica exacta P(min_successes <= X <= max_successes)
    sin aproximaciones, usando combinatoria entera (math.comb).
    """
    if population_size <= 0:
        raise ValueError("population_size debe ser mayor que 0.")
    if not (0 <= success_states <= population_size):
        raise ValueError("success_states debe estar entre 0 y population_size.")
    if not (0 <= sample_size <= population_size):
        raise ValueError("sample_size debe estar entre 0 y population_size.")
    if min_successes < 0:
        raise ValueError("min_successes no puede ser negativo.")

    upper_bound = sample_size if max_successes is None else max_successes
    if upper_bound < min_successes:
        raise ValueError("max_successes no puede ser menor que min_successes.")

    low_k = max(0, min_successes, sample_size - (population_size - success_states))
    high_k = min(upper_bound, sample_size, success_states)
    if low_k > high_k:
        return 0.0

    total_ways = math.comb(population_size, sample_size)
    if total_ways == 0:
        return 0.0

    favorable = sum(
        math.comb(success_states, k)
        * math.comb(population_size - success_states, sample_size - k)
        for k in range(low_k, high_k + 1)
    )
    return round(favorable / total_ways, 6)


class DeckLaboratoryService:
    """
    Laboratorio estadístico y simulador Goldfish Multi-TCG con soporte opcional
    de caché en Redis 7 para análisis deterministas.
    """

    def __init__(self, redis_url: str | None = None, cache_ttl_seconds: int = 300) -> None:
        self._redis_url = redis_url
        self._cache_ttl = cache_ttl_seconds

    def evaluate_hypergeometric_batch(
        self, queries: list[HypergeometricQuery]
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for q in queries:
            prob = hypergeometric_probability(
                population_size=q.population_size,
                success_states=q.success_states,
                sample_size=q.sample_size,
                min_successes=q.min_successes,
                max_successes=q.max_successes,
            )
            results.append(
                {
                    "label": q.label,
                    "population_size": q.population_size,
                    "success_states": q.success_states,
                    "sample_size": q.sample_size,
                    "min_successes": q.min_successes,
                    "max_successes": q.max_successes,
                    "probability": prob,
                    "percentage": round(prob * 100.0, 2),
                }
            )
        return results

    def analyze_deck(
        self,
        *,
        tcg_id: SupportedLabTCG,
        cards: list[DeckCardSpec],
        going_first: bool = True,
        enable_mulligan: bool = True,
        iterations: int = 1000,
        rng_seed: int | None = 42,
        custom_targets: list[TargetGroupSpec] | None = None,
    ) -> dict[str, Any]:
        expanded = self._expand_deck(cards)
        total_cards = len(expanded)
        if total_cards < 5:
            raise ValueError("El mazo debe contener al menos 5 cartas para analizarse.")

        cache_key: str | None = None
        if rng_seed is not None:
            cache_key = self._build_cache_key(
                tcg_id=tcg_id,
                cards=cards,
                going_first=going_first,
                enable_mulligan=enable_mulligan,
                iterations=iterations,
                rng_seed=rng_seed,
                custom_targets=custom_targets or [],
            )
            cached_payload = self._read_redis_cache(cache_key)
            if cached_payload is not None:
                cached_payload["cached"] = True
                return cached_payload

        role_counts = Counter(c["role"] for c in expanded)
        exact_probs = self._compute_exact_probabilities(
            tcg_id=tcg_id,
            expanded=expanded,
            going_first=going_first,
            custom_targets=custom_targets or [],
        )
        mc_stats = self._run_monte_carlo_hands(
            tcg_id=tcg_id,
            expanded=expanded,
            going_first=going_first,
            enable_mulligan=enable_mulligan,
            iterations=iterations,
            rng_seed=rng_seed,
        )
        recommendations = self._build_ratio_recommendations(
            tcg_id=tcg_id,
            total_cards=total_cards,
            role_counts=role_counts,
            expanded=expanded,
            mc_stats=mc_stats,
        )

        payload: dict[str, Any] = {
            "tcg_id": tcg_id,
            "total_cards": total_cards,
            "role_breakdown": dict(role_counts),
            "exact_probabilities": exact_probs,
            "monte_carlo": mc_stats,
            "ratio_recommendations": recommendations,
            "cached": False,
        }
        if cache_key is not None:
            self._write_redis_cache(cache_key, payload)
        return payload

    def run_goldfish_simulation(
        self,
        *,
        tcg_id: SupportedLabTCG,
        cards: list[DeckCardSpec],
        turns: int = 3,
        going_first: bool = True,
        enable_mulligan: bool = True,
        rng_seed: int | None = 42,
    ) -> dict[str, Any]:
        expanded = self._expand_deck(cards)
        if len(expanded) < 8:
            raise ValueError("El mazo requiere al menos 8 cartas para simular turnos Goldfish.")

        rng = random.Random(rng_seed)
        if tcg_id == "duel_monsters":
            return self._goldfish_ygo(expanded, turns=turns, going_first=going_first, rng=rng)
        if tcg_id == "pokemon":
            return self._goldfish_pokemon(expanded, turns=turns, going_first=going_first, rng=rng)
        if tcg_id == "magic":
            return self._goldfish_magic(
                expanded,
                turns=turns,
                going_first=going_first,
                enable_mulligan=enable_mulligan,
                rng=rng,
            )
        return self._goldfish_ygo(expanded, turns=turns, going_first=going_first, rng=rng)

    # --- Cálculo exacto y Monte Carlo ---

    def _expand_deck(self, cards: list[DeckCardSpec]) -> list[dict[str, Any]]:
        expanded: list[dict[str, Any]] = []
        for spec in cards:
            role_norm = spec.role.strip().lower()
            for _ in range(spec.quantity):
                expanded.append(
                    {
                        "card_id": spec.card_id.strip(),
                        "role": role_norm,
                        "cost": spec.cost,
                        "is_key_card": spec.is_key_card,
                    }
                )
        return expanded

    def _compute_exact_probabilities(
        self,
        *,
        tcg_id: SupportedLabTCG,
        expanded: list[dict[str, Any]],
        going_first: bool,
        custom_targets: list[TargetGroupSpec],
    ) -> dict[str, float]:
        n_total = len(expanded)
        probs: dict[str, float] = {}

        if tcg_id == "duel_monsters":
            hand_n = min(n_total, 5 if going_first else 6)
            starters = sum(1 for c in expanded if c["role"] in {"starter", "engine"})
            handtraps = sum(1 for c in expanded if c["role"] in {"handtrap", "board_breaker"})
            garnets = sum(1 for c in expanded if c["role"] == "garnet")

            probs["open_at_least_one_starter"] = hypergeometric_probability(
                population_size=n_total,
                success_states=starters,
                sample_size=hand_n,
                min_successes=1,
            )
            probs["open_at_least_one_interaction"] = hypergeometric_probability(
                population_size=n_total,
                success_states=handtraps,
                sample_size=min(n_total, 5),
                min_successes=1,
            )
            probs["avoid_all_garnets"] = hypergeometric_probability(
                population_size=n_total,
                success_states=garnets,
                sample_size=hand_n,
                min_successes=0,
                max_successes=0,
            )
        elif tcg_id == "pokemon":
            hand_n = min(n_total, 7)
            basics = sum(1 for c in expanded if c["role"] in {"basic_pokemon", "starter"})
            draw_trainers = sum(1 for c in expanded if c["role"] in {"supporter", "item"})
            key_cards = sum(1 for c in expanded if c["is_key_card"])

            probs["open_basic_without_mulligan"] = hypergeometric_probability(
                population_size=n_total,
                success_states=basics,
                sample_size=hand_n,
                min_successes=1,
            )
            probs["open_trainer_consistency"] = hypergeometric_probability(
                population_size=n_total,
                success_states=draw_trainers,
                sample_size=hand_n,
                min_successes=1,
            )
            probs["unconditional_key_card_in_6_prizes"] = hypergeometric_probability(
                population_size=n_total,
                success_states=key_cards,
                sample_size=min(n_total, 6),
                min_successes=1,
            )
        else:
            hand_n = min(n_total, 7)
            lands = sum(1 for c in expanded if c["role"] == "land")
            early_drops = sum(1 for c in expanded if c["role"] != "land" and c["cost"] <= 2)

            probs["open_2_to_4_lands"] = hypergeometric_probability(
                population_size=n_total,
                success_states=lands,
                sample_size=hand_n,
                min_successes=min(2, hand_n),
                max_successes=min(4, hand_n),
            )
            probs["open_early_play_mv2_or_less"] = hypergeometric_probability(
                population_size=n_total,
                success_states=early_drops,
                sample_size=hand_n,
                min_successes=1,
            )
            probs["open_5plus_lands_flood"] = hypergeometric_probability(
                population_size=n_total,
                success_states=lands,
                sample_size=hand_n,
                min_successes=min(5, hand_n),
            )

        default_hand = min(n_total, (5 if going_first else 6) if tcg_id == "duel_monsters" else 7)
        for target in custom_targets:
            id_set = {cid.strip() for cid in target.card_ids}
            role_match = target.role.strip().lower() if target.role else None
            k_count = sum(
                1
                for c in expanded
                if (role_match and c["role"] == role_match) or (c["card_id"] in id_set)
            )
            sample_n = min(n_total, target.sample_size or default_hand)
            probs[f"custom:{target.label}"] = hypergeometric_probability(
                population_size=n_total,
                success_states=k_count,
                sample_size=sample_n,
                min_successes=min(target.min_copies, sample_n),
                max_successes=(
                    min(target.max_copies, sample_n)
                    if target.max_copies is not None
                    else None
                ),
            )

        return probs

    def _run_monte_carlo_hands(
        self,
        *,
        tcg_id: SupportedLabTCG,
        expanded: list[dict[str, Any]],
        going_first: bool,
        enable_mulligan: bool,
        iterations: int,
        rng_seed: int | None,
    ) -> dict[str, Any]:
        rng = random.Random(rng_seed)
        n_total = len(expanded)

        playable_hits = 0
        brick_hits = 0
        mulligan_hits = 0
        ideal_curve_hits = 0
        garnet_hits = 0
        key_prized_hits = 0
        mana_screw_hits = 0
        mana_flood_hits = 0

        has_tagged_starters = any(c["role"] in {"starter", "engine"} for c in expanded)
        deck_has_basics = any(c["role"] in {"basic_pokemon", "starter"} for c in expanded)

        for _ in range(iterations):
            if tcg_id == "duel_monsters":
                draw_n = min(n_total, 5 if going_first else 6)
                hand = rng.sample(expanded, draw_n)
                if has_tagged_starters:
                    has_starter = any(c["role"] in {"starter", "engine"} for c in hand)
                else:
                    has_starter = any(
                        c["role"] not in {"garnet", "handtrap", "board_breaker"} and c["cost"] <= 4
                        for c in hand
                    )
                drew_garnet = any(c["role"] == "garnet" for c in hand)
                combo_pieces = sum(
                    1 for c in hand if c["role"] in {"starter", "engine", "extender"}
                )
                if drew_garnet:
                    garnet_hits += 1
                if has_starter:
                    playable_hits += 1
                else:
                    brick_hits += 1
                if has_starter and combo_pieces >= 2 and not drew_garnet:
                    ideal_curve_hits += 1

            elif tcg_id == "pokemon":
                draw_n = min(n_total, 7)
                indices = list(range(n_total))
                rng.shuffle(indices)
                hand = [expanded[i] for i in indices[:draw_n]]

                had_mulligan = not any(c["role"] in {"basic_pokemon", "starter"} for c in hand)
                if had_mulligan:
                    mulligan_hits += 1
                    if deck_has_basics:
                        for _attempt in range(15):
                            rng.shuffle(indices)
                            hand = [expanded[i] for i in indices[:draw_n]]
                            if any(c["role"] in {"basic_pokemon", "starter"} for c in hand):
                                break
                        else:
                            basic_idx = next(
                                idx
                                for idx, c in enumerate(expanded)
                                if c["role"] in {"basic_pokemon", "starter"}
                            )
                            rest = [idx for idx in range(n_total) if idx != basic_idx]
                            rng.shuffle(rest)
                            indices = [basic_idx] + rest
                            hand = [expanded[i] for i in indices[:draw_n]]

                remaining = [expanded[i] for i in indices[draw_n:]]
                prizes = remaining[: min(6, len(remaining))]
                if any(c["is_key_card"] for c in prizes):
                    key_prized_hits += 1

                has_trainer = any(c["role"] in {"supporter", "item"} for c in hand)
                has_energy = any(c["role"] == "energy" for c in hand)
                is_playable = deck_has_basics and (has_trainer or has_energy)
                if is_playable:
                    playable_hits += 1
                else:
                    brick_hits += 1
                if deck_has_basics and has_trainer and has_energy:
                    ideal_curve_hits += 1

            else:
                draw_n = min(n_total, 7)
                hand = rng.sample(expanded, draw_n)
                lands = sum(1 for c in hand if c["role"] == "land")

                if enable_mulligan and draw_n >= 7 and (lands < 2 or lands > 5):
                    mulligan_hits += 1
                    hand7 = list(rng.sample(expanded, 7))
                    lands7 = sum(1 for c in hand7 if c["role"] == "land")
                    if lands7 > 3:
                        drop_idx = next(i for i, c in enumerate(hand7) if c["role"] == "land")
                    else:
                        nonlands = [(i, c["cost"]) for i, c in enumerate(hand7) if c["role"] != "land"]
                        drop_idx = max(nonlands, key=lambda x: x[1])[0] if nonlands else 0
                    hand7.pop(drop_idx)
                    hand = hand7
                    lands = sum(1 for c in hand if c["role"] == "land")

                if lands <= 1:
                    mana_screw_hits += 1
                if lands >= 5:
                    mana_flood_hits += 1

                has_early = any(c["role"] != "land" and c["cost"] <= 2 for c in hand)
                has_mid = any(c["role"] != "land" and c["cost"] <= 3 for c in hand)
                is_playable = (2 <= lands <= 4) and has_mid
                if is_playable:
                    playable_hits += 1
                else:
                    brick_hits += 1
                if (2 <= lands <= 4) and has_early:
                    ideal_curve_hits += 1

        base: dict[str, Any] = {
            "iterations": iterations,
            "playable_hand_rate": round(playable_hits / iterations, 4),
            "brick_rate": round(brick_hits / iterations, 4),
            "mulligan_rate": round(mulligan_hits / iterations, 4),
            "ideal_curve_rate": round(ideal_curve_hits / iterations, 4),
        }
        if tcg_id == "duel_monsters":
            base["garnet_drawn_rate"] = round(garnet_hits / iterations, 4)
        elif tcg_id == "pokemon":
            base["key_card_prized_rate"] = round(key_prized_hits / iterations, 4)
        else:
            base["mana_screw_rate"] = round(mana_screw_hits / iterations, 4)
            base["mana_flood_rate"] = round(mana_flood_hits / iterations, 4)
        return base

    def _build_ratio_recommendations(
        self,
        *,
        tcg_id: SupportedLabTCG,
        total_cards: int,
        role_counts: Counter[str],
        expanded: list[dict[str, Any]],
        mc_stats: dict[str, Any],
    ) -> list[str]:
        recs: list[str] = []

        if tcg_id == "duel_monsters":
            if mc_stats["brick_rate"] > 0.22:
                recs.append(
                    "Tasa de brick elevada: considera subir tus starters/buscadores a 12-14 copias por cada 40 cartas."
                )
            if role_counts.get("garnet", 0) >= 3 or mc_stats.get("garnet_drawn_rate", 0.0) > 0.25:
                recs.append(
                    "Alta frecuencia de Garnets en mano inicial: reduce piezas que requieren permanecer en el mazo."
                )
            if total_cards > 44 and mc_stats["brick_rate"] > 0.18:
                recs.append(
                    f"El mazo tiene {total_cards} cartas; recortar hacia 40 suele mejorar la densidad de starters."
                )
        elif tcg_id == "pokemon":
            if role_counts.get("basic_pokemon", 0) + role_counts.get("starter", 0) == 0:
                recs.append(
                    "El mazo no registra Pokémon Básicos (basic_pokemon); es indispensable incluir al menos uno."
                )
            elif mc_stats["mulligan_rate"] > 0.35:
                recs.append(
                    "Tasa de mulligan forzado alta: considera llevar entre 10 y 14 Pokémon Básicos para no regalar robos extra al rival."
                )
            if mc_stats.get("key_card_prized_rate", 0.0) > 0.12:
                recs.append(
                    "Riesgo notable de enviar cartas clave a los 6 premios: añade copia de respaldo o buscador de premios."
                )
            if mc_stats["playable_hand_rate"] < 0.70:
                recs.append(
                    "Baja fluidez de apertura: incrementa la proporción de Supporters e Items de búsqueda."
                )
        else:
            if mc_stats.get("mana_screw_rate", 0.0) > 0.20:
                recs.append(
                    "Riesgo elevado de mana screw: considera añadir 2-3 tierras o aceleradores de coste bajo."
                )
            if mc_stats.get("mana_flood_rate", 0.0) > 0.18:
                recs.append(
                    "Exceso de tierras detectado (mana flood): recorta 1-2 tierras o reemplázalas por tierras con utilidad."
                )
            nonlands = [c["cost"] for c in expanded if c["role"] != "land"]
            avg_mv = (sum(nonlands) / len(nonlands)) if nonlands else 0.0
            if avg_mv > 3.4 or mc_stats["ideal_curve_rate"] < 0.55:
                recs.append(
                    f"Curva pesada (coste medio no-tierra {avg_mv:.2f}): incorpora más jugadas de turno 1 y 2."
                )

        if not recs:
            recs.append("Ratios consistentes para aperturas competitivas según los parámetros simulados.")
        return recs

    # --- Simuladores Goldfish de 3 turnos por TCG ---

    def _goldfish_ygo(
        self,
        expanded: list[dict[str, Any]],
        *,
        turns: int,
        going_first: bool,
        rng: random.Random,
    ) -> dict[str, Any]:
        library = list(expanded)
        rng.shuffle(library)

        opening_n = min(5, len(library))
        hand = [library.pop(0) for _ in range(opening_n)]
        opening_snapshot = list(hand)
        board: list[dict[str, Any]] = []
        turn_logs: list[dict[str, Any]] = []
        total_played = 0

        has_tagged_starters = any(c["role"] in {"starter", "engine"} for c in expanded)

        for t in range(1, turns + 1):
            drawn: list[str] = []
            # Regla Master Rule: quien va primero no roba en el Turno 1
            if not (t == 1 and going_first) and library:
                card_drawn = library.pop(0)
                hand.append(card_drawn)
                drawn.append(card_drawn["card_id"])

            actions: list[str] = []
            starter_idx = next(
                (
                    i
                    for i, c in enumerate(hand)
                    if (
                        c["role"] in {"starter", "engine"}
                        if has_tagged_starters
                        else (
                            c["role"] not in {"garnet", "handtrap", "board_breaker"}
                            and c["cost"] <= 4
                        )
                    )
                ),
                None,
            )
            if starter_idx is not None:
                starter_card = hand.pop(starter_idx)
                board.append(starter_card)
                total_played += 1
                actions.append(f"Normal Summon / Starter: {starter_card['card_id']}")

                extenders = [c for c in hand if c["role"] in {"extender", "engine"}]
                for ext in extenders[:2]:
                    hand.remove(ext)
                    board.append(ext)
                    total_played += 1
                    actions.append(f"Extender / Combo: {ext['card_id']}")
            else:
                actions.append("Sin starter disponible en mano (turno pasivo).")

            handtraps_held = sum(1 for c in hand if c["role"] in {"handtrap", "board_breaker"})
            garnets_stuck = sum(1 for c in hand if c["role"] == "garnet")

            turn_logs.append(
                {
                    "turn": t,
                    "cards_drawn": drawn,
                    "actions_taken": actions,
                    "supporters_played": 0,
                    "board_count": len(board),
                    "hand_count": len(hand),
                    "resources": {
                        "live_interactions_held": handtraps_held,
                        "dead_garnets_in_hand": garnets_stuck,
                    },
                }
            )

        garnets_end = sum(1 for c in hand if c["role"] == "garnet")
        raw_score = min(100, max(0, (len(board) * 22) + (total_played * 8) - (garnets_end * 15)))
        return {
            "tcg_id": "duel_monsters",
            "turns_simulated": turns,
            "going_first": going_first,
            "mulligans_taken": 0,
            "prizes_set_aside": 0,
            "opening_hand": [c["card_id"] for c in opening_snapshot],
            "turn_logs": turn_logs,
            "summary": {
                "consistency_score": raw_score,
                "consistency_grade": self._score_to_grade(raw_score),
                "total_cards_played": total_played,
                "final_board_count": len(board),
                "final_lands_or_mana": 0,
                "dead_garnets_in_hand": garnets_end,
            },
        }

    def _goldfish_pokemon(
        self,
        expanded: list[dict[str, Any]],
        *,
        turns: int,
        going_first: bool,
        rng: random.Random,
    ) -> dict[str, Any]:
        deck_has_basics = any(c["role"] in {"basic_pokemon", "starter"} for c in expanded)
        library = list(expanded)
        rng.shuffle(library)

        open_n = min(7, len(library))
        hand = library[:open_n]
        mulligans_taken = 0

        if not any(c["role"] in {"basic_pokemon", "starter"} for c in hand):
            mulligans_taken += 1
            if deck_has_basics:
                for _ in range(15):
                    rng.shuffle(library)
                    hand = library[:open_n]
                    if any(c["role"] in {"basic_pokemon", "starter"} for c in hand):
                        break
                    mulligans_taken += 1
                else:
                    basic_card = next(
                        c for c in library if c["role"] in {"basic_pokemon", "starter"}
                    )
                    library.remove(basic_card)
                    rng.shuffle(library)
                    library.insert(0, basic_card)
                    hand = library[:open_n]

        hand = [library.pop(0) for _ in range(open_n)]
        opening_snapshot = list(hand)

        prize_n = min(6, max(0, len(library) - turns))
        prizes = [library.pop(0) for _ in range(prize_n)]

        board: list[dict[str, Any]] = []
        energies_attached = 0
        total_played = 0

        # Setup inicial: bajar Pokémon Básicos (Activo + hasta 5 en Banca)
        for c in list(hand):
            if c["role"] in {"basic_pokemon", "starter"} and len(board) < 6:
                hand.remove(c)
                board.append(c)
                total_played += 1

        turn_logs: list[dict[str, Any]] = []
        for t in range(1, turns + 1):
            drawn: list[str] = []
            if library:
                d = library.pop(0)
                hand.append(d)
                drawn.append(d["card_id"])

            actions: list[str] = []
            supporters_played = 0

            # Bajar nuevos Básicos a Banca
            for c in list(hand):
                if c["role"] in {"basic_pokemon", "starter"} and len(board) < 6:
                    hand.remove(c)
                    board.append(c)
                    total_played += 1
                    actions.append(f"Bench Basic: {c['card_id']}")

            # Items libres
            items = [c for c in hand if c["role"] == "item"]
            for it in items[:2]:
                hand.remove(it)
                total_played += 1
                actions.append(f"Play Item: {it['card_id']}")

            # Regla Pokémon TCG: quien va primero no puede jugar Supporter en Turno 1
            if not (t == 1 and going_first):
                sup = next((c for c in hand if c["role"] == "supporter"), None)
                if sup is not None:
                    hand.remove(sup)
                    supporters_played = 1
                    total_played += 1
                    actions.append(f"Play Supporter: {sup['card_id']}")

            # 1 Energía por turno
            energy = next((c for c in hand if c["role"] == "energy"), None)
            if energy is not None and board:
                hand.remove(energy)
                energies_attached += 1
                total_played += 1
                actions.append(f"Attach Energy: {energy['card_id']}")

            # Evoluciones a partir de Turno 2
            if t >= 2 and board:
                evos = [c for c in hand if c["role"] == "evolution"]
                for ev in evos[:2]:
                    hand.remove(ev)
                    board.append(ev)
                    total_played += 1
                    actions.append(f"Evolve Pokémon: {ev['card_id']}")

            if not actions:
                actions.append("Sin jugadas de desarrollo disponibles en este turno.")

            turn_logs.append(
                {
                    "turn": t,
                    "cards_drawn": drawn,
                    "actions_taken": actions,
                    "supporters_played": supporters_played,
                    "board_count": len(board),
                    "hand_count": len(hand),
                    "resources": {
                        "energies_attached": energies_attached,
                        "prizes_remaining": len(prizes),
                        "key_cards_in_prizes": sum(1 for p in prizes if p["is_key_card"]),
                    },
                }
            )

        raw_score = min(
            100,
            max(0, (len(board) * 14) + (energies_attached * 15) + (total_played * 5) - (mulligans_taken * 8)),
        )
        return {
            "tcg_id": "pokemon",
            "turns_simulated": turns,
            "going_first": going_first,
            "mulligans_taken": mulligans_taken,
            "prizes_set_aside": len(prizes),
            "opening_hand": [c["card_id"] for c in opening_snapshot],
            "turn_logs": turn_logs,
            "summary": {
                "consistency_score": raw_score,
                "consistency_grade": self._score_to_grade(raw_score),
                "total_cards_played": total_played,
                "final_board_count": len(board),
                "final_lands_or_mana": energies_attached,
                "dead_garnets_in_hand": 0,
            },
        }

    def _goldfish_magic(
        self,
        expanded: list[dict[str, Any]],
        *,
        turns: int,
        going_first: bool,
        enable_mulligan: bool,
        rng: random.Random,
    ) -> dict[str, Any]:
        library = list(expanded)
        rng.shuffle(library)

        open_n = min(7, len(library))
        hand = [library.pop(0) for _ in range(open_n)]
        mulligans_taken = 0

        lands_in_open = sum(1 for c in hand if c["role"] == "land")
        if enable_mulligan and open_n >= 7 and (lands_in_open < 2 or lands_in_open > 5):
            mulligans_taken = 1
            library.extend(hand)
            rng.shuffle(library)
            hand = [library.pop(0) for _ in range(7)]
            if sum(1 for c in hand if c["role"] == "land") > 3:
                bottom_card = next(c for c in hand if c["role"] == "land")
            else:
                nonlands = [c for c in hand if c["role"] != "land"]
                bottom_card = max(nonlands, key=lambda c: c["cost"]) if nonlands else hand[0]
            hand.remove(bottom_card)
            library.append(bottom_card)

        opening_snapshot = list(hand)
        lands_in_play = 0
        permanents_on_board = 0
        total_played = 0
        total_mana_available = 0
        total_mana_spent = 0
        turn_logs: list[dict[str, Any]] = []

        for t in range(1, turns + 1):
            drawn: list[str] = []
            if not (t == 1 and going_first) and library:
                d = library.pop(0)
                hand.append(d)
                drawn.append(d["card_id"])

            actions: list[str] = []
            land_card = next((c for c in hand if c["role"] == "land"), None)
            if land_card is not None:
                hand.remove(land_card)
                lands_in_play += 1
                permanents_on_board += 1
                total_played += 1
                actions.append(f"Land Drop: {land_card['card_id']}")

            mana_left = lands_in_play
            total_mana_available += mana_left

            # Lanzar hechizos aprovechando la curva de mayor a menor coste disponible
            castable = sorted(
                [c for c in hand if c["role"] != "land" and c["cost"] <= mana_left],
                key=lambda c: c["cost"],
                reverse=True,
            )
            for spell in castable:
                if spell in hand and spell["cost"] <= mana_left:
                    hand.remove(spell)
                    mana_left -= spell["cost"]
                    total_mana_spent += spell["cost"]
                    total_played += 1
                    if spell["role"] != "spell":
                        permanents_on_board += 1
                    actions.append(f"Cast ({spell['cost']} mana): {spell['card_id']}")

            if not actions:
                actions.append("Paso sin jugada (sin tierra ni hechizos costeables).")

            turn_logs.append(
                {
                    "turn": t,
                    "cards_drawn": drawn,
                    "actions_taken": actions,
                    "supporters_played": 0,
                    "board_count": permanents_on_board,
                    "hand_count": len(hand),
                    "resources": {
                        "lands_in_play": lands_in_play,
                        "mana_spent_this_turn": lands_in_play - mana_left,
                        "unspent_mana": mana_left,
                    },
                }
            )

        curve_eff = (total_mana_spent / total_mana_available) if total_mana_available > 0 else 0.0
        raw_score = min(
            100,
            max(0, int((lands_in_play * 18) + (curve_eff * 45) - (mulligans_taken * 5))),
        )
        return {
            "tcg_id": "magic",
            "turns_simulated": turns,
            "going_first": going_first,
            "mulligans_taken": mulligans_taken,
            "prizes_set_aside": 0,
            "opening_hand": [c["card_id"] for c in opening_snapshot],
            "turn_logs": turn_logs,
            "summary": {
                "consistency_score": raw_score,
                "consistency_grade": self._score_to_grade(raw_score),
                "total_cards_played": total_played,
                "final_board_count": permanents_on_board,
                "final_lands_or_mana": lands_in_play,
                "curve_efficiency": round(curve_eff, 4),
                "dead_garnets_in_hand": 0,
            },
        }

    def _score_to_grade(self, score: int) -> str:
        if score >= 85:
            return "S"
        if score >= 70:
            return "A"
        if score >= 55:
            return "B"
        if score >= 40:
            return "C"
        return "D"

    # --- Caché opcional Redis 7 (best-effort) ---

    def _build_cache_key(
        self,
        *,
        tcg_id: str,
        cards: list[DeckCardSpec],
        going_first: bool,
        enable_mulligan: bool,
        iterations: int,
        rng_seed: int,
        custom_targets: list[TargetGroupSpec],
    ) -> str:
        canonical = {
            "tcg_id": tcg_id,
            "cards": sorted(
                [c.model_dump() for c in cards],
                key=lambda x: (x["card_id"], x["role"], x["cost"]),
            ),
            "going_first": going_first,
            "enable_mulligan": enable_mulligan,
            "iterations": iterations,
            "rng_seed": rng_seed,
            "custom_targets": [t.model_dump() for t in custom_targets],
        }
        digest = hashlib.sha256(
            json.dumps(canonical, sort_keys=True).encode("utf-8")
        ).hexdigest()[:24]
        return f"deck_lab:analysis:{digest}"

    def _read_redis_cache(self, key: str) -> dict[str, Any] | None:
        if not self._redis_url:
            return None
        try:
            import redis

            client = redis.from_url(self._redis_url, socket_connect_timeout=1)
            raw = client.get(key)
            if not raw:
                return None
            return json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
        except Exception:
            return None

    def _write_redis_cache(self, key: str, payload: dict[str, Any]) -> None:
        if not self._redis_url:
            return
        try:
            import redis

            client = redis.from_url(self._redis_url, socket_connect_timeout=1)
            client.setex(key, self._cache_ttl, json.dumps(payload))
        except Exception:
            return