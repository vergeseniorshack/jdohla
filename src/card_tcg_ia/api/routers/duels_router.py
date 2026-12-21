# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
﻿from __future__ import annotations

import uuid
from typing import Any, Callable

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from card_tcg_ia.ai.narrator import AnimeNarrator, NarrationLine
from card_tcg_ia.ai.strategist import HeuristicStrategist
from card_tcg_ia.core.events import EventBus


class CreateDuelRequest(BaseModel):
    tcg_id: str = "duel_monsters"


def build_duels_router(
    *,
    session_store: Any,
    plugins: dict[str, Any],
    active_sessions: dict[str, dict[str, Any]],
    replay_store: Any,
    instantiate_plugin: Callable[[Any], Any],
    create_tcg_state: Callable[..., Any],
    persist_live_session: Callable[..., None],
    get_or_restore_session: Callable[[str], dict[str, Any] | None],
    serialize_narration: Callable[[list[Any]], list[Any]],
    evaluate_plugin_victory: Callable[[Any, Any], tuple[Any, Any]],
    step_plugin_turn: Callable[..., Any],
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/duels", tags=["duels"])

    @router.get("")
    def list_duels(
        limit: int = Query(default=20, ge=1, le=100),
        tcg_id: str | None = Query(default=None),
    ) -> dict[str, Any]:
        items = session_store.list_recent_duels(limit=limit, tcg_id=tcg_id)
        return {"count": len(items), "duels": items}

    @router.post("")
    def create_duel(payload: CreateDuelRequest) -> dict[str, Any]:
        tcg_id = payload.tcg_id.strip().lower()
        plugin_entry = plugins.get(tcg_id)
        if plugin_entry is None:
            raise HTTPException(status_code=400, detail=f"TCG '{tcg_id}' no soportado.")

        bus = EventBus()
        narrator = AnimeNarrator(event_bus=bus)
        plugin = instantiate_plugin(plugin_entry)
        state = create_tcg_state(tcg_id=tcg_id, plugin=plugin, event_bus=bus)
        state.game_id = f"{tcg_id}-{uuid.uuid4().hex[:8]}"

        if not narrator.history:
            narrator.history.append(
                NarrationLine(
                    event_type="duel_initialized",
                    style="shonen_duel",
                    headline=f"¡DUELO DE {tcg_id.upper()} INICIADO!",
                    body=f"Comienza el turno {state.turn} en fase {state.phase}.",
                    tags=[tcg_id, "setup"],
                )
            )

        session = {
            "tcg_id": tcg_id,
            "plugin": plugin,
            "bus": bus,
            "narrator": narrator,
            "strategist": HeuristicStrategist(),
            "state": state,
        }
        active_sessions[state.game_id] = session
        persist_live_session(session)

        serialized_narration = serialize_narration(narrator.history)
        replay_store.record_snapshot(
            game_id=state.game_id,
            tcg_id=tcg_id,
            state=state,
            narration=serialized_narration,
            step_index=0,
        )

        return {
            "game_id": state.game_id,
            "tcg_id": tcg_id,
            "turn": state.turn,
            "phase": state.phase,
            "active_player_id": state.active_player_id,
            "state": state.model_dump(),
            "narration": serialized_narration,
        }

    @router.get("/{game_id}")
    def get_duel_state(game_id: str) -> dict[str, Any]:
        session = get_or_restore_session(game_id)
        if session is None:
            raise HTTPException(status_code=404, detail="Partida no encontrada.")

        state = session["state"]
        plugin = session["plugin"]
        strategist: HeuristicStrategist = session["strategist"]
        winner, reason = evaluate_plugin_victory(plugin, state)
        suggestion = strategist.suggest_move(state, state.active_player_id)

        return {
            "game_id": game_id,
            "tcg_id": session["tcg_id"],
            "winner": winner.player_id if winner else None,
            "victory_reason": reason,
            "suggested_move": {
                "action_type": suggestion.action_type,
                "card_id": suggestion.card_id,
                "reason": getattr(suggestion, "reason", ""),
            },
            "state": state.model_dump(),
            "narration": serialize_narration(session["narrator"].history),
        }

    @router.post("/{game_id}/step")
    def advance_duel_step(game_id: str) -> dict[str, Any]:
        session = get_or_restore_session(game_id)
        if session is None:
            raise HTTPException(status_code=404, detail="Partida no encontrada.")

        if not replay_store.list_timeline(game_id):
            replay_store.record_snapshot(
                game_id=game_id,
                tcg_id=str(session["tcg_id"]),
                state=session["state"],
                narration=serialize_narration(session["narrator"].history),
                step_index=0,
            )

        prev_len = len(session["narrator"].history)
        state = step_plugin_turn(session["plugin"], session["state"], event_bus=session["bus"])
        session["state"] = state

        if len(session["narrator"].history) == prev_len:
            session["narrator"].history.append(
                NarrationLine(
                    event_type="turn_advanced",
                    style="shonen_duel",
                    headline=f"Turno {state.turn} — {state.phase}",
                    body=f"Turno activo para {state.active_player_id}.",
                    tags=[str(session["tcg_id"]), "step"],
                )
            )

        winner, reason = evaluate_plugin_victory(session["plugin"], state)
        winner_id = winner.player_id if winner else None
        persist_live_session(session, winner_player_id=winner_id, victory_reason=reason)

        serialized_narration = serialize_narration(session["narrator"].history)
        replay_store.record_snapshot(
            game_id=game_id,
            tcg_id=str(session["tcg_id"]),
            state=state,
            narration=serialized_narration,
        )

        return {
            "game_id": game_id,
            "turn": state.turn,
            "phase": state.phase,
            "active_player_id": state.active_player_id,
            "winner": winner_id,
            "victory_reason": reason,
            "narration": serialized_narration,
        }

    return router
