# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import json
from typing import Any

from card_tcg_ia.config import AppSettings, get_settings
from card_tcg_ia.core.models import GameState

try:
    import psycopg
except ImportError:  # pragma: no cover
    psycopg = None  # type: ignore[assignment]

try:
    import redis
except ImportError:  # pragma: no cover
    redis = None  # type: ignore[assignment]


def _normalize_pg_dsn(database_url: str) -> str:
    if database_url.startswith("postgresql+psycopg://"):
        return database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    return database_url


def _json_default(obj: Any) -> Any:
    if hasattr(obj, "model_dump"):
        return obj.model_dump(mode="json")
    if hasattr(obj, "__dict__"):
        return dict(obj.__dict__)
    return str(obj)


def _to_json_safe(data: Any) -> Any:
    return json.loads(json.dumps(data, ensure_ascii=False, default=_json_default))


def _extract_turn(state: Any) -> int:
    for attr in ("turn", "turn_number"):
        val = getattr(state, attr, None)
        if isinstance(val, int):
            return val
    return 1


def _extract_phase(state: Any) -> str:
    for attr in ("phase", "current_phase"):
        val = getattr(state, attr, None)
        if val is not None:
            return str(getattr(val, "value", val))
    return "main"


class DuelSessionStore:
    """
    Repositorio durable de sesiones de duelo en 3 niveles:
    1. Redis 7 (`tcg:duel:session:{game_id}`): lectura rápida de partidas activas con TTL.
    2. PostgreSQL 17 (`duel_sessions`): registro persistente e historial consultable.
    3. Respaldo en memoria (`_ram_snapshots`): permite correr tests unitarios sin Docker.
    """

    def __init__(
        self,
        settings: AppSettings | None = None,
        *,
        enable_external_io: bool = True,
        redis_ttl_seconds: int = 86400,
    ) -> None:
        self.settings = settings or get_settings()
        self.enable_external_io = enable_external_io
        self.redis_ttl_seconds = redis_ttl_seconds
        self._ram_snapshots: dict[str, dict[str, Any]] = {}
        self.last_pg_error: str | None = None
        self.last_redis_error: str | None = None

    @property
    def pg_dsn(self) -> str:
        return _normalize_pg_dsn(self.settings.database_url)

    def _redis_client(self) -> Any | None:
        if not self.enable_external_io or redis is None:
            return None
        try:
            return redis.Redis.from_url(
                self.settings.redis_url,
                decode_responses=True,
                socket_connect_timeout=1.5,
            )
        except Exception as exc:
            self.last_redis_error = f"{type(exc).__name__}: {exc}"
            return None

    def save_duel(
        self,
        *,
        tcg_id: str,
        state: GameState,
        narration: list[Any],
        winner_player_id: str | None = None,
        victory_reason: str | None = None,
    ) -> dict[str, Any]:
        game_id = str(state.game_id)
        turn_num = _extract_turn(state)
        phase_str = _extract_phase(state)
        active_pid = str(getattr(state, "active_player_id", ""))
        state_dict = _to_json_safe(state.model_dump(mode="json"))
        narration_list = _to_json_safe(list(narration))

        envelope: dict[str, Any] = {
            "game_id": game_id,
            "tcg_id": tcg_id,
            "turn_number": turn_num,
            "current_phase": phase_str,
            "active_player_id": active_pid,
            "winner_player_id": winner_player_id,
            "victory_reason": victory_reason,
            "state_snapshot": state_dict,
            "narration_log": narration_list,
        }
        self._ram_snapshots[game_id] = envelope

        r_client = self._redis_client()
        if r_client is not None:
            try:
                r_client.setex(
                    f"tcg:duel:session:{game_id}",
                    max(60, self.redis_ttl_seconds),
                    json.dumps(envelope, ensure_ascii=False),
                )
            except Exception as exc:
                self.last_redis_error = f"{type(exc).__name__}: {exc}"

        if self.enable_external_io and psycopg is not None:
            try:
                with psycopg.connect(self.pg_dsn, connect_timeout=2) as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO duel_sessions (
                                game_id, tcg_id, turn, phase,
                                active_player_id, winner_player_id, victory_reason,
                                state_snapshot, narration_log, updated_at
                            ) VALUES (
                                %s, %s, %s, %s, %s, %s, %s,
                                %s::jsonb, %s::jsonb, NOW()
                            )
                            ON CONFLICT (game_id) DO UPDATE SET
                                turn = EXCLUDED.turn,
                                phase = EXCLUDED.phase,
                                active_player_id = EXCLUDED.active_player_id,
                                winner_player_id = EXCLUDED.winner_player_id,
                                victory_reason = EXCLUDED.victory_reason,
                                state_snapshot = EXCLUDED.state_snapshot,
                                narration_log = EXCLUDED.narration_log,
                                updated_at = NOW()
                            """,
                            (
                                game_id,
                                tcg_id,
                                turn_num,
                                phase_str,
                                active_pid,
                                winner_player_id,
                                victory_reason,
                                json.dumps(state_dict, ensure_ascii=False),
                                json.dumps(narration_list, ensure_ascii=False),
                            ),
                        )
                    conn.commit()
                self.last_pg_error = None
            except Exception as exc:
                self.last_pg_error = f"{type(exc).__name__}: {exc}"

        return envelope

    def load_duel_envelope(self, game_id: str) -> dict[str, Any] | None:
        r_client = self._redis_client()
        if r_client is not None:
            try:
                raw = r_client.get(f"tcg:duel:session:{game_id}")
                if isinstance(raw, str) and raw:
                    parsed = json.loads(raw)
                    if isinstance(parsed, dict):
                        self._ram_snapshots[game_id] = parsed
                        return parsed
            except Exception as exc:
                self.last_redis_error = f"{type(exc).__name__}: {exc}"

        if self.enable_external_io and psycopg is not None:
            try:
                with psycopg.connect(self.pg_dsn, connect_timeout=2) as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            SELECT game_id, tcg_id, turn, phase,
                                   active_player_id, winner_player_id, victory_reason,
                                   state_snapshot, narration_log
                            FROM duel_sessions
                            WHERE game_id = %s
                            """,
                            (game_id,),
                        )
                        row = cur.fetchone()
                        if row:
                            envelope = {
                                "game_id": str(row[0]),
                                "tcg_id": str(row[1]),
                                "turn_number": int(row[2]),
                                "current_phase": str(row[3]),
                                "active_player_id": str(row[4]),
                                "winner_player_id": str(row[5]) if row[5] is not None else None,
                                "victory_reason": str(row[6]) if row[6] is not None else None,
                                "state_snapshot": _to_json_safe(dict(row[7] or {})),
                                "narration_log": _to_json_safe(list(row[8] or [])),
                            }
                            self._ram_snapshots[game_id] = envelope
                            if r_client is not None:
                                try:
                                    r_client.setex(
                                        f"tcg:duel:session:{game_id}",
                                        max(60, self.redis_ttl_seconds),
                                        json.dumps(envelope, ensure_ascii=False),
                                    )
                                except Exception as exc:
                                    self.last_redis_error = f"{type(exc).__name__}: {exc}"
                            self.last_pg_error = None
                            return envelope
            except Exception as exc:
                self.last_pg_error = f"{type(exc).__name__}: {exc}"

        return self._ram_snapshots.get(game_id)

    def list_recent_duels(self, limit: int = 20, tcg_id: str | None = None) -> list[dict[str, Any]]:
        safe_limit = max(1, min(100, int(limit)))
        if self.enable_external_io and psycopg is not None:
            try:
                with psycopg.connect(self.pg_dsn, connect_timeout=2) as conn:
                    with conn.cursor() as cur:
                        if tcg_id:
                            cur.execute(
                                """
                                SELECT game_id, tcg_id, turn, phase,
                                       active_player_id, winner_player_id, victory_reason, updated_at
                                FROM duel_sessions
                                WHERE tcg_id = %s
                                ORDER BY updated_at DESC
                                LIMIT %s
                                """,
                                (tcg_id.strip().lower(), safe_limit),
                            )
                        else:
                            cur.execute(
                                """
                                SELECT game_id, tcg_id, turn, phase,
                                       active_player_id, winner_player_id, victory_reason, updated_at
                                FROM duel_sessions
                                ORDER BY updated_at DESC
                                LIMIT %s
                                """,
                                (safe_limit,),
                            )
                        rows = cur.fetchall()
                        if rows:
                            return [
                                {
                                    "game_id": str(r[0]),
                                    "tcg_id": str(r[1]),
                                    "turn": int(r[2]),
                                    "phase": str(r[3]),
                                    "active_player_id": str(r[4]),
                                    "winner": str(r[5]) if r[5] is not None else None,
                                    "victory_reason": str(r[6]) if r[6] is not None else None,
                                    "updated_at": r[7].isoformat() if r[7] is not None else None,
                                }
                                for r in rows
                            ]
            except Exception as exc:
                self.last_pg_error = f"{type(exc).__name__}: {exc}"

        items = list(self._ram_snapshots.values())
        if tcg_id:
            target = tcg_id.strip().lower()
            items = [i for i in items if i["tcg_id"] == target]
        items = list(reversed(items))[:safe_limit]
        return [
            {
                "game_id": i["game_id"],
                "tcg_id": i["tcg_id"],
                "turn": i["turn_number"],
                "phase": i["current_phase"],
                "active_player_id": i["active_player_id"],
                "winner": i["winner_player_id"],
                "victory_reason": i["victory_reason"],
                "updated_at": None,
            }
            for i in items
        ]