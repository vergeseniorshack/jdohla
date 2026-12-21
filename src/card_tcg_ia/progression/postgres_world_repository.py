# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import json
from typing import Any

class PostgresWorldRepository:
    """Repositorio de liquidaciones idempotentes de mundos TCG en PostgreSQL 17."""

    def __init__(self, pool: Any = None, *, dsn: str | None = None) -> None:
        self._pool = pool
        self._dsn = dsn

    def _connection(self):
        if self._pool is not None:
            return self._pool.connection()
        if self._dsn:
            import psycopg
            return psycopg.connect(self._dsn)
        raise RuntimeError("PostgresWorldRepository requires either 'pool' or 'dsn'.")

    def get_settlement(self, settlement_key: str) -> dict[str, Any] | None:
        sql = """
            SELECT settlement_key, user_id, tcg_id, room_id, outcome,
                   ruleset_version, format_id, session_game_id, payload_json, created_at
            FROM tcg_world_settlements
            WHERE settlement_key = %s
        """
        with self._pool.connection() as conn, conn.cursor() as cur:
            cur.execute(sql, (settlement_key,))
            row = cur.fetchone()
            if not row:
                return None
            return {
                "settlement_key": row[0],
                "user_id": str(row[1]),
                "tcg_id": row[2],
                "room_id": row[3],
                "outcome": row[4],
                "ruleset_version": row[5],
                "format_id": row[6],
                "session_game_id": row[7],
                "payload": row[8] if isinstance(row[8], dict) else json.loads(row[8] or "{}"),
                "created_at": row[9],
            }

    def record_settlement_idempotent(
        self,
        *,
        settlement_key: str,
        user_id: str,
        tcg_id: str,
        room_id: str,
        outcome: str,
        payload: dict[str, Any],
        ruleset_version: str = "baseline",
        format_id: str = "standard",
        session_game_id: str | None = None,
    ) -> tuple[bool, dict[str, Any]]:
        """
        Inserta la liquidación si no existe.
        Devuelve `(inserted, settlement_record)`.
        """
        insert_sql = """
            INSERT INTO tcg_world_settlements (
                settlement_key,
                user_id,
                tcg_id,
                room_id,
                outcome,
                ruleset_version,
                format_id,
                session_game_id,
                payload_json
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
            ON CONFLICT (settlement_key) DO NOTHING
            RETURNING settlement_key
        """
        payload_json = json.dumps(payload, ensure_ascii=False)
        with self._pool.connection() as conn, conn.cursor() as cur:
            cur.execute(
                insert_sql,
                (
                    settlement_key,
                    user_id,
                    tcg_id,
                    room_id,
                    outcome,
                    ruleset_version,
                    format_id,
                    session_game_id,
                    payload_json,
                ),
            )
            inserted_row = cur.fetchone()
            conn.commit()

        existing = self.get_settlement(settlement_key) or {
            "settlement_key": settlement_key,
            "user_id": user_id,
            "tcg_id": tcg_id,
            "room_id": room_id,
            "outcome": outcome,
            "ruleset_version": ruleset_version,
            "format_id": format_id,
            "session_game_id": session_game_id,
            "payload": payload,
        }
        return (inserted_row is not None), existing