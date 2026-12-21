from __future__ import annotations

import inspect
import json
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field

from card_tcg_ia.ai.assist_context import build_assist_payload
from card_tcg_ia.ai.narrator import AnimeNarrator, NarrationLine
from card_tcg_ia.ai.strategist import HeuristicStrategist
from card_tcg_ia.api.infra.ai_security import (
    AIQuotaTracker,
    sanitize_untrusted_prompt_text,
)
from card_tcg_ia.core.events import EventBus
from card_tcg_ia.main import PLUGINS, _create_tcg_state, step_plugin_turn

TrainingTCG = Literal["duel_monsters", "pokemon", "magic"]
TrainingFocus = Literal[
    "new_unlocks", "defense_chains", "opening_tempo", "pressure_finish"
]
SessionStatus = Literal["active", "paused", "completed"]

MENTOR_PROFILES: dict[str, dict[str, str]] = {
    "duel_monsters": {
        "mentor_id": "mentor-ygo-kc",
        "mentor_name": "Instructor KC de Duelos",
        "title": "Analista de Cadenas y Ventanas",
        "default_drill": "No actives efectos de disrupción antes de confirmar el objetivo del rival.",
    },
    "pokemon": {
        "mentor_id": "mentor-pkm-league",
        "mentor_name": "Entrenadora de Banca",
        "title": "Estratega de Tempo y Premios",
        "default_drill": "Administra energías y cambios para no quedar atrapado en el Puesto Activo.",
    },
    "magic": {
        "mentor_id": "mentor-mtg-archmage",
        "mentor_name": "Archimago de la Pila",
        "title": "Árbitro de Stack y Faroles",
        "default_drill": "Conserva recursos reactivos cuando dejes maná abierto al cerrar tu fase.",
    },
}

FOCUS_TACTICAL_TIPS: dict[str, str] = {
    "new_unlocks": "Integra tus cartas recién desbloqueadas sin sobreextender tu mano inicial.",
    "defense_chains": "Identifica el cuello de botella del combo rival antes de gastar tu interacción.",
    "opening_tempo": "Asegura presencia de mesa y ventaja de recursos en los dos primeros turnos.",
    "pressure_finish": "Calcula letal contando posibles respuestas abiertas del oponente.",
}

TCG_PUNISH_CADENCE: dict[str, int] = {
    "duel_monsters": 3,
    "pokemon": 3,
    "magic": 4,
}


class TrainingSessionStore(Protocol):
    def get(self, session_id: str) -> TrainingSessionRecord | None: ...
    def upsert(self, record: TrainingSessionRecord) -> None: ...
    def list_all(self) -> list[TrainingSessionRecord]: ...
    def delete(self, session_id: str) -> None: ...


class InMemoryTrainingSessionStore:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._items: dict[str, TrainingSessionRecord] = {}

    def get(self, session_id: str) -> TrainingSessionRecord | None:
        with self._lock:
            item = self._items.get(session_id)
            return item.model_copy(deep=True) if item else None

    def upsert(self, record: TrainingSessionRecord) -> None:
        with self._lock:
            self._items[record.session_id] = record.model_copy(deep=True)

    def list_all(self) -> list[TrainingSessionRecord]:
        with self._lock:
            return [r.model_copy(deep=True) for r in self._items.values()]

    def delete(self, session_id: str) -> None:
        with self._lock:
            self._items.pop(session_id, None)


class RedisTrainingSessionStore:
    """Persistencia JSON en Redis con fallback seguro si el broker no está disponible."""

    def __init__(
        self,
        redis_client: Any,
        *,
        key_prefix: str = "card_tcg_ia:training_session:",
        ttl_seconds: int = 86400,
    ) -> None:
        self._redis = redis_client
        self._prefix = key_prefix
        self._ttl = ttl_seconds
        self._fallback = InMemoryTrainingSessionStore()

    def _key(self, session_id: str) -> str:
        return f"{self._prefix}{session_id}"

    def get(self, session_id: str) -> TrainingSessionRecord | None:
        try:
            raw = self._redis.get(self._key(session_id))
            if not raw:
                return self._fallback.get(session_id)
            payload = json.loads(raw) if isinstance(raw, (str, bytes)) else raw
            return TrainingSessionRecord.model_validate(payload)
        except Exception:
            return self._fallback.get(session_id)

    def upsert(self, record: TrainingSessionRecord) -> None:
        self._fallback.upsert(record)
        try:
            encoded = record.model_dump_json()
            if self._ttl > 0:
                self._redis.setex(self._key(record.session_id), self._ttl, encoded)
            else:
                self._redis.set(self._key(record.session_id), encoded)
        except Exception:
            pass

    def list_all(self) -> list[TrainingSessionRecord]:
        try:
            keys = list(self._redis.scan_iter(match=f"{self._prefix}*"))
            out: list[TrainingSessionRecord] = []
            for key in keys:
                raw = self._redis.get(key)
                if raw:
                    out.append(TrainingSessionRecord.model_validate_json(raw))
            return out or self._fallback.list_all()
        except Exception:
            return self._fallback.list_all()

    def delete(self, session_id: str) -> None:
        self._fallback.delete(session_id)
        try:
            self._redis.delete(self._key(session_id))
        except Exception:
            pass


def _invoke_create_state(tcg_id: str, plugin: Any, bus: EventBus) -> Any:
    sig = inspect.signature(_create_tcg_state)
    params = sig.parameters
    kwargs: dict[str, Any] = {}
    if "tcg_id" in params:
        kwargs["tcg_id"] = tcg_id
    if "plugin" in params:
        kwargs["plugin"] = plugin
    if "event_bus" in params:
        kwargs["event_bus"] = bus

    required_named = [
        p
        for p in params.values()
        if p.default is inspect.Parameter.empty
        and p.kind
        in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY)
    ]
    if kwargs and len(kwargs) >= len(required_named):
        return _create_tcg_state(**kwargs)
    return _create_tcg_state(plugin)


def _invoke_step_turn(plugin: Any, state: Any, bus: EventBus) -> Any:
    sig = inspect.signature(step_plugin_turn)
    if "event_bus" in sig.parameters:
        return step_plugin_turn(plugin, state, event_bus=bus)
    return step_plugin_turn(plugin, state)


def _sanitize_state_for_assist(state: Any) -> dict[str, Any] | None:
    """Extrae solo metadatos públicos de turno/fase sin filtrar manos ocultas ni RNG privado."""
    if state is None:
        return None
    return {
        "game_id": getattr(state, "game_id", None),
        "turn": getattr(state, "turn", None),
        "phase": getattr(state, "phase", None),
        "active_player_id": getattr(state, "active_player_id", None),
    }


def _invoke_assist_payload(
    *,
    state: Any,
    strategist: HeuristicStrategist | None,
    tcg_id: str,
    format_id: str,
    provider_name: str,
    user_question: str,
    focus: str,
    mentor_level: int,
) -> dict[str, Any]:
    sig = inspect.signature(build_assist_payload)
    params = sig.parameters
    safe_state = _sanitize_state_for_assist(state)

    recommendation: Any = None
    if strategist is not None and state is not None:
        for method_name in ("recommend", "evaluate", "analyze", "suggest_action"):
            fn = getattr(strategist, method_name, None)
            if callable(fn):
                try:
                    recommendation = fn(state)
                    break
                except Exception:
                    continue

    candidate_kwargs: dict[str, Any] = {
        "state": safe_state,
        "game_state": safe_state,
        "tcg_id": tcg_id,
        "format_id": format_id,
        "provider_name": provider_name,
        "provider": provider_name,
        "user_question": user_question,
        "question": user_question,
        "strategist": strategist,
        "recommendation": recommendation,
    }

    accepts_var_kw = any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
    )
    filtered_kwargs = {
        k: v
        for k, v in candidate_kwargs.items()
        if (k in params or accepts_var_kw) and v is not None
    }

    try:
        result = build_assist_payload(**filtered_kwargs)
        if hasattr(result, "model_dump"):
            payload = result.model_dump(mode="json")
        elif isinstance(result, dict):
            payload = dict(result)
        else:
            payload = {"advice": str(result)}
    except TypeError:
        payload = {}

    payload.setdefault("tcg_id", tcg_id)
    payload.setdefault("format_id", format_id)
    payload.setdefault("provider_name", provider_name)
    payload["mentor_coaching"] = {
        "mentor_level": mentor_level,
        "focus": focus,
        "tactical_tip": FOCUS_TACTICAL_TIPS.get(
            focus, MENTOR_PROFILES[tcg_id]["default_drill"]
        ),
        "sanitized_question": user_question,
    }
    return payload


class TrainingSessionRecord(BaseModel):
    session_id: str
    user_id: str
    tcg_id: TrainingTCG
    player_level: int = Field(ge=1)
    mentor_level: int = Field(ge=2)
    focus: TrainingFocus = "new_unlocks"
    status: SessionStatus = "active"
    unlocked_mechanics: list[str] = Field(default_factory=list)
    turns_played: int = 0
    hints_used: int = 0
    drills_passed: int = 0
    mistakes_punished: int = 0
    last_feedback: str = ""
    started_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    updated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    ended_at: str | None = None
    summary: dict[str, Any] | None = None


class TrainingMentorService:
    """
    Orquesta el sparring adaptativo (mentor_level = player_level + 1) sobre el motor
    de duelos y el copiloto IA existentes, sin otorgar monedas ni alterar rankings.
    """

    def __init__(
        self,
        *,
        quota_tracker: AIQuotaTracker | None = None,
        world_repo: Any | None = None,
        session_store: TrainingSessionStore | None = None,
        max_mentor_level: int = 99,
    ) -> None:
        self._quota = quota_tracker or AIQuotaTracker()
        self._world_repo = world_repo
        self._store: TrainingSessionStore = session_store or InMemoryTrainingSessionStore()
        self._max_mentor_level = max(2, max_mentor_level)
        self._lock = threading.RLock()
        self._runtime: dict[str, dict[str, Any]] = {}

    def resolve_player_level(self, user_id: str, tcg_id: TrainingTCG) -> int:
        repo = self._world_repo
        if repo is None:
            return 1
        for method_name in (
            "get_player_tcg_level",
            "get_tcg_progress",
            "get_player_progress",
            "get_profile",
        ):
            fn = getattr(repo, method_name, None)
            if not callable(fn):
                continue
            try:
                data = fn(user_id, tcg_id)
                if isinstance(data, int) and data >= 1:
                    return data
                if isinstance(data, dict):
                    for key in ("level", "stage_level", "rank_level", "spark_level"):
                        val = data.get(key)
                        if isinstance(val, int) and val >= 1:
                            return val
            except TypeError:
                try:
                    data = fn(user_id)
                    if isinstance(data, dict):
                        by_tcg = (data.get("tcg_levels") or {}).get(tcg_id)
                        if isinstance(by_tcg, int) and by_tcg >= 1:
                            return by_tcg
                except Exception:
                    continue
            except Exception:
                continue
        return 1

    def get_mentor_overview(
        self,
        *,
        user_id: str,
        tcg_id: TrainingTCG,
        unlocked_mechanics: list[str] | None = None,
    ) -> dict[str, Any]:
        if tcg_id not in MENTOR_PROFILES:
            raise ValueError(f"TCG '{tcg_id}' no soportado para entrenamiento.")

        player_level = self.resolve_player_level(user_id, tcg_id)
        mentor_level = min(player_level + 1, self._max_mentor_level)
        profile = MENTOR_PROFILES[tcg_id]
        unlocks = [m.strip() for m in (unlocked_mechanics or []) if m and m.strip()]

        sessions = sorted(
            self._store.list_all(),
            key=lambda s: s.updated_at,
            reverse=True,
        )
        active_session = next(
            (
                s.model_dump()
                for s in sessions
                if s.user_id == user_id
                and s.tcg_id == tcg_id
                and s.status in {"active", "paused"}
            ),
            None,
        )

        return {
            "user_id": user_id,
            "tcg_id": tcg_id,
            "player_level": player_level,
            "mentor_level": mentor_level,
            "difficulty_delta": mentor_level - player_level,
            "mentor": profile,
            "unlocked_mechanics": unlocks,
            "recommended_drill": (
                f"Practicar con {unlocks[-1]} frente a un rival Nv. {mentor_level}"
                if unlocks
                else profile["default_drill"]
            ),
            "economy_rewards_enabled": False,
            "active_session": active_session,
        }

    def start_session(
        self,
        *,
        user_id: str,
        tcg_id: TrainingTCG,
        focus: TrainingFocus = "new_unlocks",
        unlocked_mechanics: list[str] | None = None,
    ) -> dict[str, Any]:
        plugin_entry = PLUGINS.get(tcg_id)
        if plugin_entry is None or tcg_id not in MENTOR_PROFILES:
            raise ValueError(f"TCG '{tcg_id}' no soportado para entrenamiento.")

        player_level = self.resolve_player_level(user_id, tcg_id)
        mentor_level = min(player_level + 1, self._max_mentor_level)
        profile = MENTOR_PROFILES[tcg_id]
        unlocks = [m.strip() for m in (unlocked_mechanics or []) if m and m.strip()]

        bus = EventBus()
        narrator = AnimeNarrator(event_bus=bus)
        plugin = plugin_entry() if callable(plugin_entry) else plugin_entry
        state = _invoke_create_state(tcg_id=tcg_id, plugin=plugin, bus=bus)

        session_id = f"trn-ai-{tcg_id[:3]}-{uuid.uuid4().hex[:10]}"
        if hasattr(state, "game_id"):
            state.game_id = session_id

        opening_feedback = (
            f"{profile['mentor_name']} (Nv. {mentor_level}) te espera. "
            f"Foco: {focus}. "
            + (
                f"Pon a prueba tus desbloqueos recientes: {', '.join(unlocks)}."
                if unlocks
                else profile["default_drill"]
            )
        )

        narrator.history.append(
            NarrationLine(
                event_type="training_started",
                style="shonen_duel",
                headline=f"SPARRING Nv. {player_level} vs Nv. {mentor_level}",
                body=opening_feedback,
                tags=[tcg_id, "training", focus],
            )
        )

        record = TrainingSessionRecord(
            session_id=session_id,
            user_id=user_id,
            tcg_id=tcg_id,
            player_level=player_level,
            mentor_level=mentor_level,
            focus=focus,
            status="active",
            unlocked_mechanics=unlocks,
            last_feedback=opening_feedback,
        )

        with self._lock:
            self._store.upsert(record)
            self._runtime[session_id] = {
                "plugin": plugin,
                "bus": bus,
                "narrator": narrator,
                "strategist": HeuristicStrategist(),
                "state": state,
            }
            return self._serialize_session(session_id, record)

    def get_session(self, session_id: str) -> TrainingSessionRecord | None:
        return self._store.get(session_id)

    def _evaluate_turn_feedback(
        self, record: TrainingSessionRecord, action_note: str
    ) -> tuple[bool, str]:
        cadence = TCG_PUNISH_CADENCE.get(record.tcg_id, 3)
        note_lc = action_note.lower()
        risky_signal = (
            record.tcg_id == "duel_monsters"
            and record.focus == "defense_chains"
            and any(k in note_lc for k in ("ciego", "sin confirmar", "blind"))
        ) or (
            record.tcg_id == "magic"
            and any(k in note_lc for k in ("tap out", "sin mana", "0 mana"))
        ) or (
            record.tcg_id == "pokemon"
            and any(k in note_lc for k in ("atrapado", "sin cambio", "stuck"))
        )
        punished = risky_signal or (record.turns_played % cadence == 0)
        mentor_name = MENTOR_PROFILES[record.tcg_id]["mentor_name"]
        if punished:
            reason = (
                "expusiste tu interacción sin confirmar ventana."
                if record.tcg_id == "duel_monsters"
                else "dejaste huecos de energía o cambio en el activo."
                if record.tcg_id == "pokemon"
                else "cerraste la fase dejando la pila vulnerable."
            )
            return True, (
                f"Castigo de Nv. {record.mentor_level}: {reason} "
                f"Turno {record.turns_played}. {FOCUS_TACTICAL_TIPS[record.focus]}"
            )
        return False, (
            f"Buen control en turno {record.turns_played}. Mantén el ritmo frente a "
            f"{mentor_name}."
        )

    def step_session(
        self,
        *,
        session_id: str,
        focus_override: TrainingFocus | None = None,
        action_note: str = "",
    ) -> dict[str, Any]:
        sanitized = sanitize_untrusted_prompt_text(
            action_note, field_name="action_note", max_len=240
        )

        with self._lock:
            record = self._store.get(session_id)
            if record is None:
                raise KeyError(f"Sesión de entrenamiento '{session_id}' no encontrada.")
            if record.status == "completed":
                raise ValueError(
                    "La sesión ya fue cerrada; inicia una nueva para entrenar."
                )

            runtime = self._runtime.get(session_id)
            if runtime is None:
                plugin_entry = PLUGINS.get(record.tcg_id)
                bus = EventBus()
                plugin = (
                    plugin_entry() if callable(plugin_entry) else plugin_entry
                )
                state = _invoke_create_state(record.tcg_id, plugin, bus)
                runtime = {
                    "plugin": plugin,
                    "bus": bus,
                    "narrator": AnimeNarrator(event_bus=bus),
                    "strategist": HeuristicStrategist(),
                    "state": state,
                }
                self._runtime[session_id] = runtime

            if focus_override is not None:
                record.focus = focus_override
            record.status = "active"

            state = _invoke_step_turn(
                runtime["plugin"], runtime["state"], runtime["bus"]
            )
            runtime["state"] = state
            record.turns_played += 1

            punished, feedback = self._evaluate_turn_feedback(
                record, sanitized["sanitized_text"]
            )
            if punished:
                record.mistakes_punished += 1
            else:
                record.drills_passed += 1

            record.last_feedback = feedback
            record.updated_at = datetime.now(timezone.utc).isoformat()
            self._store.upsert(record)

            runtime["narrator"].history.append(
                NarrationLine(
                    event_type="training_turn_eval",
                    style="shonen_duel",
                    headline=f"Evaluación Mentor Nv. {record.mentor_level}",
                    body=feedback,
                    tags=[record.tcg_id, "training", record.focus],
                )
            )

            serialized = self._serialize_session(session_id, record)
            serialized["input_security"] = {
                "isolated": True,
                "prompt_injection_filtered": bool(sanitized.get("flagged_injection")),
            }
            return serialized

    def request_hint(
        self,
        *,
        session_id: str,
        question: str = "",
        provider_name: str = "byok-generic",
    ) -> dict[str, Any]:
        with self._lock:
            record = self._store.get(session_id)
            runtime = self._runtime.get(session_id)
            if record is None:
                raise KeyError(f"Sesión de entrenamiento '{session_id}' no encontrada.")
            if record.status == "completed":
                raise ValueError("No puedes pedir pistas en una sesión cerrada.")
            state_snapshot = runtime["state"] if runtime else None
            strategist = runtime["strategist"] if runtime else None

        quota_raw = self._quota.check_and_consume(f"training:{session_id}")
        quota = (
            quota_raw.model_dump(mode="json")
            if hasattr(quota_raw, "model_dump")
            else quota_raw
        )

        sanitized = sanitize_untrusted_prompt_text(question, field_name="question")
        directive = _invoke_assist_payload(
            state=state_snapshot,
            strategist=strategist,
            tcg_id=record.tcg_id,
            format_id=f"mentor-lv-{record.mentor_level}",
            provider_name=provider_name,
            user_question=sanitized["sanitized_text"],
            focus=record.focus,
            mentor_level=record.mentor_level,
        )

        with self._lock:
            current = self._store.get(session_id) or record
            current.hints_used += 1
            current.updated_at = datetime.now(timezone.utc).isoformat()
            self._store.upsert(current)
            hints_used = current.hints_used

        return {
            "session_id": session_id,
            "mentor_level": record.mentor_level,
            "focus": record.focus,
            "hints_used": hints_used,
            "quota": quota,
            "prompt_security": {
                "untrusted_input_isolated": True,
                "prompt_injection_filtered": bool(sanitized.get("flagged_injection")),
            },
            "directive": directive,
        }

    def pause_session(self, session_id: str) -> dict[str, Any]:
        with self._lock:
            record = self._store.get(session_id)
            if record is None:
                raise KeyError(f"Sesión de entrenamiento '{session_id}' no encontrada.")
            if record.status == "completed":
                raise ValueError("La sesión ya finalizó.")
            record.status = "paused"
            record.updated_at = datetime.now(timezone.utc).isoformat()
            self._store.upsert(record)
            return self._serialize_session(session_id, record)

    def exit_session(self, session_id: str) -> dict[str, Any]:
        with self._lock:
            record = self._store.get(session_id)
            if record is None:
                raise KeyError(f"Sesión de entrenamiento '{session_id}' no encontrada.")

            if record.status != "completed":
                now_iso = datetime.now(timezone.utc).isoformat()
                record.status = "completed"
                record.ended_at = now_iso
                record.updated_at = now_iso
                total_evals = record.drills_passed + record.mistakes_punished
                readiness_pct = (
                    round((record.drills_passed / total_evals) * 100.0, 1)
                    if total_evals > 0
                    else 0.0
                )
                record.summary = {
                    "turns_played": record.turns_played,
                    "drills_passed": record.drills_passed,
                    "mistakes_punished": record.mistakes_punished,
                    "hints_used": record.hints_used,
                    "readiness_pct": readiness_pct,
                    "next_step": (
                        f"Listo para desafiar el nivel {record.mentor_level}"
                        if readiness_pct >= 60.0
                        else f"Repite un sparring de '{record.focus}' antes de subir"
                    ),
                    "economy_rewards_granted": False,
                }
                self._store.upsert(record)
                self._runtime.pop(session_id, None)

            return self._serialize_session(session_id, record)

    def prune_completed_sessions(self, max_age_seconds: int = 3600) -> int:
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=max_age_seconds)
        removed = 0
        with self._lock:
            for rec in self._store.list_all():
                if rec.status != "completed" or not rec.ended_at:
                    continue
                try:
                    ended_dt = datetime.fromisoformat(rec.ended_at)
                except ValueError:
                    continue
                if ended_dt <= cutoff:
                    self._store.delete(rec.session_id)
                    self._runtime.pop(rec.session_id, None)
                    removed += 1
        return removed

    def _serialize_session(
        self, session_id: str, record: TrainingSessionRecord
    ) -> dict[str, Any]:
        runtime = self._runtime.get(session_id)
        state = runtime["state"] if runtime else None
        narrator = runtime["narrator"] if runtime else None

        return {
            "session": record.model_dump(),
            "turn": getattr(state, "turn", None) if state else None,
            "phase": getattr(state, "phase", None) if state else None,
            "active_player_id": (
                getattr(state, "active_player_id", None) if state else None
            ),
            "narration": (
                [
                    line.model_dump(mode="json")
                    if hasattr(line, "model_dump")
                    else line
                    for line in narrator.history
                ]
                if narrator
                else []
            ),
        }