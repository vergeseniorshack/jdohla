# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from card_tcg_ia.ai.tcg_ruleset_context import TcgPromptContextBuilder

SupportedTcgId = Literal["duel_monsters", "pokemon", "magic"]


class WorldSummary(BaseModel):
    tcg_id: SupportedTcgId
    display_name: str
    subtitle: str
    ruleset_version: str
    default_format: str
    progression_prefix: str
    matchmaking_prefix: str
    economy_prefix: str
    level_label: str
    level_value: int
    rank_label: str
    primary_currency_label: str
    primary_currency_value: int


class EnterWorldResponse(BaseModel):
    active_tcg: SupportedTcgId
    world: WorldSummary
    ai_context: dict
    overview: dict
    ranked: dict


class SettleWorldMatchRequest(BaseModel):
    room_id: str = Field(min_length=1)
    winner_user_id: str | None = None
    outcome_for_actor: Literal["win", "loss", "draw"] = "win"
    opponent_user_id: str = Field(default="ai_gate", min_length=1)
    format_id: str | None = None
    deck_archetype: str = Field(default="custom", max_length=80)
    opponent_archetype: str = Field(default="unknown", max_length=80)
    turns_taken: int = Field(default=6, ge=1, le=200)
    score_or_prizes: int = Field(default=4000, ge=0, le=50000)


class MultiTcgWorldHub:
    """Orquesta el selector de mundos (Duel Links Multi-TCG), contexto IA y liquidación idempotente."""

    def __init__(
        self,
        *,
        ygo_service,
        ygo_matchmaking,
        pokemon_service,
        pokemon_matchmaking,
        magic_service,
        magic_matchmaking,
        social_service,
        ai_memory=None,
        ruleset_builder: TcgPromptContextBuilder | None = None,
        catalog_sync=None,
    ) -> None:
        self._ygo = ygo_service
        self._ygo_mm = ygo_matchmaking
        self._pkm = pokemon_service
        self._pkm_mm = pokemon_matchmaking
        self._mtg = magic_service
        self._mtg_mm = magic_matchmaking
        self._social = social_service
        self._ai_memory = ai_memory
        self._ruleset_builder = ruleset_builder or TcgPromptContextBuilder()
        self._catalog_sync = catalog_sync
        self._settled_rooms: dict[str, dict] = {}

    def _get_social_profile_safe(self, user_id: str) -> dict:
        if hasattr(self._social, "get_or_create_profile"):
            profile = self._social.get_or_create_profile(user_id)
            if isinstance(profile, dict):
                return profile
        profiles = getattr(self._social, "_profiles", None)
        if isinstance(profiles, dict):
            existing = profiles.get(user_id)
            if isinstance(existing, dict):
                return existing
        return {"active_tcg": "duel_monsters"}

    def _set_active_world_safe(self, user_id: str, tcg_id: SupportedTcgId) -> None:
        if hasattr(self._social, "set_active_world"):
            self._social.set_active_world(user_id, tcg_id)
            return
        profiles = getattr(self._social, "_profiles", None)
        if isinstance(profiles, dict):
            profile = profiles.setdefault(user_id, {})
            if isinstance(profile, dict):
                profile["active_tcg"] = tcg_id

    def _build_world_summary(self, user_id: str, tcg_id: SupportedTcgId) -> WorldSummary:
        spec = self._ruleset_builder.get_ruleset(tcg_id)

        if tcg_id == "duel_monsters":
            ov = self._ygo.get_world_overview(user_id).model_dump(mode="json")
            rk = self._ygo_mm.get_ranked_profile(user_id).model_dump(mode="json")
            return WorldSummary(
                tcg_id="duel_monsters",
                display_name="Yu-Gi-Oh! Duel World",
                subtitle="Speed Duel · Master Duel · Portal IA · Cajas Finitas",
                ruleset_version=spec.ruleset_version,
                default_format=spec.default_format,
                progression_prefix="/api/v1/progression/duel_monsters",
                matchmaking_prefix="/api/v1/matchmaking/duel_monsters",
                economy_prefix="/api/v1/economy/duel_monsters",
                level_label="Stage",
                level_value=int(ov["stage"]),
                rank_label=rk["rank_label"],
                primary_currency_label="Gems",
                primary_currency_value=int(ov["wallet"]["gems"]),
            )

        if tcg_id == "pokemon":
            ov = self._pkm.get_trainer_overview(user_id).model_dump(mode="json")
            rk = self._pkm_mm.get_ranked_profile(user_id).model_dump(mode="json")
            return WorldSummary(
                tcg_id="pokemon",
                display_name="Pokémon TCG Live & Pocket Hub",
                subtitle="Standard 60 · Pocket 20 · Arceus League · Wonder Pick",
                ruleset_version=spec.ruleset_version,
                default_format=spec.default_format,
                progression_prefix="/api/v1/progression/pokemon",
                matchmaking_prefix="/api/v1/matchmaking/pokemon",
                economy_prefix="/api/v1/economy/pokemon",
                level_label="Trainer Lv",
                level_value=int(ov["trainer_level"]),
                rank_label=rk["league"],
                primary_currency_label="Crystals",
                primary_currency_value=int(ov["wallet"]["crystals"]),
            )

        ov = self._mtg.get_overview(user_id).model_dump(mode="json")
        rk = self._mtg_mm.get_ranked_profile(user_id).model_dump(mode="json")
        return WorldSummary(
            tcg_id="magic",
            display_name="MTG Arena Planeswalker Sanctum",
            subtitle="Standard Bo1/Bo3 · Brawl 100 · Mythic Ladder · Wildcard Wheel",
            ruleset_version=spec.ruleset_version,
            default_format=spec.default_format,
            progression_prefix="/api/v1/progression/magic",
            matchmaking_prefix="/api/v1/matchmaking/magic",
            economy_prefix="/api/v1/economy/magic",
            level_label="Spark Lv",
            level_value=int(ov["spark_level"]),
            rank_label=rk["rank_label"],
            primary_currency_label="Gold",
            primary_currency_value=int(ov["wallet"]["gold"]),
        )

    def list_worlds(self, user_id: str) -> dict:
        profile = self._get_social_profile_safe(user_id)
        raw_active = profile.get("active_tcg", "duel_monsters")
        active_tcg: SupportedTcgId = (
            raw_active if raw_active in ("duel_monsters", "pokemon", "magic") else "duel_monsters"
        )  # type: ignore[assignment]
        worlds = [
            self._build_world_summary(user_id, tid).model_dump(mode="json")
            for tid in ("duel_monsters", "pokemon", "magic")
        ]
        return {"active_tcg": active_tcg, "worlds": worlds}

    def enter_world(self, user_id: str, tcg_id: SupportedTcgId) -> EnterWorldResponse:
        summary = self._build_world_summary(user_id, tcg_id)
        self._set_active_world_safe(user_id, tcg_id)
        if hasattr(self._social, "set_presence"):
            self._social.set_presence(user_id, "online", f"En {summary.display_name}")

        if tcg_id == "duel_monsters":
            overview = self._ygo.get_world_overview(user_id).model_dump(mode="json")
            ranked = self._ygo_mm.get_ranked_profile(user_id).model_dump(mode="json")
        elif tcg_id == "pokemon":
            overview = self._pkm.get_trainer_overview(user_id).model_dump(mode="json")
            ranked = self._pkm_mm.get_ranked_profile(user_id).model_dump(mode="json")
        else:
            overview = self._mtg.get_overview(user_id).model_dump(mode="json")
            ranked = self._mtg_mm.get_ranked_profile(user_id).model_dump(mode="json")

        ai_context = self._ruleset_builder.build_system_directive(
            tcg_id,
            format_id=summary.default_format,
            provider_name="byok-agnostic",
        )

        return EnterWorldResponse(
            active_tcg=tcg_id,
            world=summary,
            ai_context=ai_context,
            overview=overview,
            ranked=ranked,
        )

    def settle_match(
        self, user_id: str, tcg_id: SupportedTcgId, payload: SettleWorldMatchRequest
    ) -> dict:
        settlement_key = f"{user_id}:{tcg_id}:{payload.room_id}"
        if settlement_key in self._settled_rooms:
            replay = dict(self._settled_rooms[settlement_key])
            replay["idempotent_replay"] = True
            return replay

        social_recorded = False
        if hasattr(self._social, "record_match"):
            self._social.record_match(
                user_id=user_id,
                opponent_user_id=payload.opponent_user_id,
                tcg_id=tcg_id,
                outcome=payload.outcome_for_actor,
            )
            social_recorded = True

        ai_recorded = False
        if self._ai_memory is not None and hasattr(self._ai_memory, "record_match_outcome"):
            try:
                self._ai_memory.record_match_outcome(
                    player_key=user_id,
                    opponent_key=payload.opponent_user_id,
                    tcg_id=tcg_id,
                    result=payload.outcome_for_actor,
                    deck_archetype=payload.deck_archetype,
                    opponent_archetype=payload.opponent_archetype,
                )
                ai_recorded = True
            except Exception:
                ai_recorded = False

        ai_context = self._ruleset_builder.build_system_directive(
            tcg_id,
            format_id=payload.format_id,
            provider_name="byok-agnostic",
        )

        result = {
            "tcg_id": tcg_id,
            "room_id": payload.room_id,
            "outcome": payload.outcome_for_actor,
            "idempotent_replay": False,
            "social_history_recorded": social_recorded,
            "ai_memory_recorded": ai_recorded,
            "ruleset_version": ai_context["ruleset_version"],
            "world": self._build_world_summary(user_id, tcg_id).model_dump(mode="json"),
        }
        self._settled_rooms[settlement_key] = dict(result)
        return result