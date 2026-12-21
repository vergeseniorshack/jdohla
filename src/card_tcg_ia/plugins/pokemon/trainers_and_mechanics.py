from __future__ import annotations

import random
from typing import Any

from card_tcg_ia.core.models import Card, GameState, PlayerState

TRAINER_SUBTYPES = {"item", "supporter", "stadium", "tool"}
ROTATION_CONDITIONS = {"asleep", "paralyzed", "confused"}


def apply_special_condition(pokemon: Card, condition: str, applied_turn: int) -> None:
    """Aplica una condición especial respetando exclusividad mutua de estados de rotación."""
    cond = condition.lower()
    current = set(pokemon.metadata.get("special_conditions", []))
    if cond in ROTATION_CONDITIONS:
        current -= ROTATION_CONDITIONS
    current.add(cond)
    pokemon.metadata["special_conditions"] = sorted(current)
    if cond == "paralyzed":
        pokemon.metadata["paralyzed_turn"] = applied_turn


def effective_max_hp(pokemon: Card) -> int:
    base_hp = int(pokemon.metadata.get("hp", 0))
    tool = pokemon.metadata.get("attached_tool")
    bonus = int(tool.get("metadata", {}).get("hp_bonus", 0)) if isinstance(tool, dict) else 0
    return max(10, base_hp + bonus)


def effective_retreat_cost(pokemon: Card) -> int:
    base_cost = int(pokemon.metadata.get("retreat_cost", 0))
    tool = pokemon.metadata.get("attached_tool")
    reduction = int(tool.get("metadata", {}).get("retreat_reduction", 0)) if isinstance(tool, dict) else 0
    return max(0, base_cost - reduction)


def effective_attack_bonus(pokemon: Card, state: GameState) -> int:
    tool = pokemon.metadata.get("attached_tool")
    bonus = int(tool.get("metadata", {}).get("attack_bonus", 0)) if isinstance(tool, dict) else 0

    atk_type = str(pokemon.metadata.get("pokemon_type", "colorless")).lower()
    stadium = get_active_stadium(state)
    if stadium is not None:
        boost_type = stadium.metadata.get("boost_type")
        if boost_type and str(boost_type).lower() == atk_type:
            bonus += int(stadium.metadata.get("attack_bonus", 0))
    return bonus


def get_active_stadium(state: GameState) -> Card | None:
    for p in state.players.values():
        st_zone = p.zones.get("stadium")
        if st_zone and st_zone.cards:
            return st_zone.cards[0]
    return None


def clear_all_stadiums(state: GameState) -> list[tuple[str, Card]]:
    removed: list[tuple[str, Card]] = []
    for pid, p in state.players.items():
        st_zone = p.zones.get("stadium")
        if st_zone and st_zone.cards:
            while st_zone.cards:
                card = st_zone.cards.pop(0)
                p.zones["discard"].cards.append(card)
                removed.append((pid, card))
    return removed


def toss_coin(coin_override: bool | None = None, rng: random.Random | None = None) -> bool:
    if coin_override is not None:
        return bool(coin_override)
    generator = rng or random
    return bool(generator.choice([True, False]))


def resolve_trainer_effect(
    state: GameState,
    player: PlayerState,
    card: Card,
    target_pokemon_id: str | None = None,
    rival_player: PlayerState | None = None,
) -> dict[str, Any] | None:
    """Ejecuta efectos declarativos estándar en metadata['effect'] para Item y Supporter."""
    effect = str(card.metadata.get("effect", "none")).lower()
    amount = int(card.metadata.get("amount", 0))

    if effect == "none":
        return {"effect": "none"}

    if effect == "draw":
        drawn_ids: list[str] = []
        deck = player.zones["deck"]
        hand = player.zones["hand"]
        for _ in range(max(0, amount)):
            if not deck.cards:
                break
            c = deck.cards.pop(0)
            hand.cards.append(c)
            drawn_ids.append(c.card_id)
        return {"effect": "draw", "drawn_count": len(drawn_ids)}

    if effect == "discard_hand_draw":
        hand = player.zones["hand"]
        discard = player.zones["discard"]
        discarded_count = len(hand.cards)
        while hand.cards:
            discard.cards.append(hand.cards.pop(0))
        deck = player.zones["deck"]
        drawn_count = 0
        for _ in range(max(0, amount)):
            if not deck.cards:
                break
            hand.cards.append(deck.cards.pop(0))
            drawn_count += 1
        return {"effect": "discard_hand_draw", "discarded": discarded_count, "drawn": drawn_count}

    if effect == "heal":
        if not target_pokemon_id:
            return None
        target = next(
            (
                c
                for z in ("active", "bench")
                for c in player.zones[z].cards
                if c.card_id == target_pokemon_id
            ),
            None,
        )
        if target is None:
            return None
        old_dmg = int(target.metadata.get("damage", 0))
        new_dmg = max(0, old_dmg - max(0, amount))
        target.metadata["damage"] = new_dmg
        if card.metadata.get("clear_conditions"):
            target.metadata["special_conditions"] = []
        return {"effect": "heal", "healed": old_dmg - new_dmg, "target": target.name}

    if effect == "switch_active":
        if not target_pokemon_id:
            return None
        active_zone = player.zones["active"]
        bench_zone = player.zones["bench"]
        if not active_zone.cards:
            return None
        b_idx = next((i for i, c in enumerate(bench_zone.cards) if c.card_id == target_pokemon_id), None)
        if b_idx is None:
            return None
        old_active = active_zone.cards[0]
        old_active.metadata["special_conditions"] = []
        new_active = bench_zone.cards.pop(b_idx)
        new_active.metadata["special_conditions"] = []
        active_zone.cards[0] = new_active
        bench_zone.cards.append(old_active)
        return {"effect": "switch_active", "new_active": new_active.name}

    if effect == "gust_bench":
        if rival_player is None or not target_pokemon_id:
            return None
        r_active = rival_player.zones["active"]
        r_bench = rival_player.zones["bench"]
        if not r_active.cards:
            return None
        b_idx = next((i for i, c in enumerate(r_bench.cards) if c.card_id == target_pokemon_id), None)
        if b_idx is None:
            return None
        old_rival_active = r_active.cards[0]
        old_rival_active.metadata["special_conditions"] = []
        pulled = r_bench.cards.pop(b_idx)
        pulled.metadata["special_conditions"] = []
        r_active.cards[0] = pulled
        r_bench.cards.append(old_rival_active)
        return {"effect": "gust_bench", "pulled_pokemon": pulled.name}

    if effect == "search_deck_to_hand":
        deck = player.zones.get("deck")
        hand = player.zones.get("hand")
        if deck is None or hand is None:
            return None
        target_name = str(card.metadata.get("target_name") or "").strip().lower()
        target_type = str(card.metadata.get("target_card_type") or "").strip().lower()
        found_idx = next(
            (
                i
                for i, c in enumerate(deck.cards)
                if (target_name and c.name.strip().lower() == target_name)
                or (not target_name and target_type and c.card_type.lower() == target_type)
            ),
            None,
        )
        if found_idx is None:
            return None
        picked = deck.cards.pop(found_idx)
        hand.cards.append(picked)
        return {"effect": "search_deck_to_hand", "card_id": picked.card_id, "card_name": picked.name}

    return {"effect": effect}